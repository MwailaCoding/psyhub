"""Wave 2 Batch C Test Suite: Payment Verification & Subscription Activation.

Reference: PH-WAVE2-MULTIAGENT-IMPL-001 (Agent 2 / R3)
Verifies:
1. Obligation binding, server pricing derivation (KES 2,000 for annual subscription).
2. STK Push initiation storing checkout_request_id, merchant_request_id, obligation_id.
3. Callback verification:
   - ResultCode == 0 vs non-zero (failed).
   - Amount matching payment.amount.
   - Idempotent callback replay (no duplicate allocations or double postings).
   - Strict matching by checkout_request_id.
4. Downstream fulfillment:
   - Atomic PaymentAllocation creation.
   - Subscription activation with 365-day entitlement.
   - payment_allocation_id linkage.
   - SubscriptionEvent immutable audit trail logged.
5. Bypass elimination:
   - POST /finance/subscriptions/activate fails closed without verified payment (402).
   - POST /api/v1/bookings/{id}/confirm requires verified payment allocation.
   - Internal webhook/events endpoints require auth and valid allocation.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.exceptions import DomainException, PermissionDeniedError, ValidationError
from backend.app.modules.finance.schemas import (
    SubscriptionActivateRequest,
    SubscriptionCheckoutRequest,
)
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.payments.enums import (
    ObligationStatus,
    ObligationType,
    PaymentPurpose,
    PaymentStatus,
)
from backend.app.modules.payments.schemas import (
    MpesaCallbackMetadata,
    MpesaCallbackMetadataItem,
    MpesaCallbackPayload,
    MpesaStkCallback,
    MpesaStkCallbackBody,
    PaymentInitiateRequest,
)
from backend.app.modules.payments.service import PaymentService
from psychhub_db.core.base import Base
import psychhub_db.models  # noqa: F401
from psychhub_db.models.identity import Role, User, UserRole
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalCategory,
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

    # Seed baseline provider and annual plan
    provider = PaymentProvider(
        id=uuid.uuid4(),
        code="mpesa_c2b",
        name="M-Pesa STK Push",
        is_active=True,
    )
    plan = SubscriptionPlan(
        id=uuid.uuid4(),
        plan_code="therapist_annual_kes",
        name="Annual Therapist Subscription",
        billing_interval="annual",
        price=Decimal("2000.00"),
        currency="KES",
        is_active=True,
    )
    session.add_all([provider, plan])
    session.commit()

    yield session
    session.close()


@pytest.fixture
def therapist(db: Session):
    user_id = uuid.uuid4()
    prof_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="therapist_c@example.com",
        password_hash="hashed",
        account_status="active",
    )
    db.add(user)
    db.flush()

    prof = ProfessionalProfile(
        id=prof_id,
        user_id=user_id,
        professional_title="Dr. Alice C",
        headline="Clinical Psychologist",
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
        email="therapist_c@example.com",
        roles=["professional"],
        account_status="active",
    )
    return principal, prof


class TestSubscriptionCheckoutAndObligation:
    def test_checkout_creates_pending_obligation_with_server_price(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()
        res = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )

        assert res["subscription"] is not None
        assert res["subscription"].status == "pending"
        assert res["obligation"] is not None
        assert res["obligation"].amount_due == Decimal("2000.00")
        assert res["obligation"].currency == "KES"
        assert res["obligation"].obligation_type == "subscription_payment"
        assert res["obligation"].target_type == "subscription"
        assert res["obligation"].status == "pending"

    def test_initiate_payment_stores_correlation_and_validates_amount(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()
        payments = PaymentService()

        checkout = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        ob_id = checkout["obligation"].id

        # Mismatched amount must be rejected
        with pytest.raises(ValidationError):
            payments.initiate_payment(
                db,
                principal,
                PaymentInitiateRequest(
                    obligation_id=ob_id,
                    provider_code="mpesa_c2b",
                    phone_number="0712345678",
                    amount=Decimal("1500.00"),
                    currency="KES",
                ),
            )

        # Correct amount succeeds and binds correlation fields
        init_res = payments.initiate_payment(
            db,
            principal,
            PaymentInitiateRequest(
                obligation_id=ob_id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )

        payment_id = init_res["payment_id"]
        payment = db.get(Payment, payment_id)
        assert payment.obligation_id == ob_id
        assert payment.checkout_request_id == init_res["checkout_request_id"]
        assert payment.merchant_request_id is not None
        assert payment.status == "pending"


class TestPaymentCallbackAndActivation:
    def test_successful_mpesa_callback_activates_subscription(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()
        payments = PaymentService()

        checkout = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        sub = checkout["subscription"]
        ob = checkout["obligation"]

        init_res = payments.initiate_payment(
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

        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="The service request is processed successfully.",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="MPESA-ACT-001"),
                            MpesaCallbackMetadataItem(Name="TransactionDate", Value=20261125010000),
                            MpesaCallbackMetadataItem(Name="PhoneNumber", Value=254712345678),
                        ]
                    ),
                )
            )
        )

        cb_res = payments.process_mpesa_callback(
            db, cb_payload, raw_body=cb_payload.model_dump_json()
        )
        assert cb_res["status"] == "completed"

        # Verify payment status and receipt
        db.refresh(sub)
        assert sub.status == "active"
        assert sub.payment_allocation_id is not None
        assert (sub.current_period_end - sub.current_period_start).days >= 365

        # Verify obligation satisfied
        db.refresh(ob)
        assert ob.status == "paid"
        assert ob.amount_paid == Decimal("2000.00")

        # Verify immutable subscription event logged
        events = db.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == sub.id)
        ).all()
        assert len(events) >= 1
        activated_event = [e for e in events if e.event_type == "activated"]
        assert len(activated_event) == 1
        assert activated_event[0].new_status == "active"
        assert activated_event[0].payment_allocation_id == sub.payment_allocation_id

    def test_failed_callback_fails_payment_and_keeps_subscription_pending(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()
        payments = PaymentService()

        checkout = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        sub = checkout["subscription"]
        ob = checkout["obligation"]

        init_res = payments.initiate_payment(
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

        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=1032,  # Cancelled by user
                    ResultDesc="Request cancelled by user.",
                )
            )
        )

        cb_res = payments.process_mpesa_callback(
            db, cb_payload, raw_body=cb_payload.model_dump_json()
        )
        assert cb_res["status"] == "failed"

        db.refresh(sub)
        assert sub.status == "pending"
        assert sub.payment_allocation_id is None

        db.refresh(ob)
        assert ob.status == "pending"

    def test_duplicate_callback_is_idempotent(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()
        payments = PaymentService()

        checkout = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        sub = checkout["subscription"]
        ob = checkout["obligation"]

        init_res = payments.initiate_payment(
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

        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=2000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="MPESA-DUP-001"),
                        ]
                    ),
                )
            )
        )

        res1 = payments.process_mpesa_callback(db, cb_payload, raw_body=cb_payload.model_dump_json())
        assert res1["status"] == "completed"

        # Replay identical callback
        res2 = payments.process_mpesa_callback(db, cb_payload, raw_body=cb_payload.model_dump_json())
        assert res2["status"] in ("duplicate", "already_processed")

        # Allocations must not be duplicated
        allocs = db.scalars(
            select(PaymentAllocation).where(PaymentAllocation.obligation_id == ob.id)
        ).all()
        assert len(allocs) == 1


class TestBypassProtection:
    def test_direct_activation_without_verified_payment_fails_closed(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()

        with pytest.raises(Exception) as exc:
            finance.activate_subscription(
                db,
                principal,
                SubscriptionActivateRequest(plan_code="therapist_annual_kes"),
            )
        assert "PAYMENT_REQUIRED_FOR_SUBSCRIPTION" in str(exc.value)

    def test_fake_allocation_id_fails_activation(self, db: Session, therapist):
        principal, prof = therapist
        finance = FinanceService()

        fake_alloc_id = uuid.uuid4()
        with pytest.raises(DomainException) as exc:
            finance.activate_subscription(
                db,
                principal,
                SubscriptionActivateRequest(
                    plan_code="therapist_annual_kes",
                    payment_allocation_id=fake_alloc_id,
                ),
            )
        assert exc.value.status_code in (400, 402, 404)


class TestM4BatchCRemediationRegressions:
    """Regression suite for M4 Batch C fixes (T1-B-05, renewal replay, ghost obligations, refunded allocation)."""

    @staticmethod
    def _build_test_client(db: Session, current_principal_holder: dict):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.app.api.dependencies.auth import get_current_principal
        from backend.app.api.dependencies.database import get_db
        from backend.app.factory import create_app
        from backend.app.modules.bookings.router import router as bookings_router
        from backend.app.modules.finance.router import router as finance_router
        from backend.app.modules.marketplace.router import internal_marketplace_router
        from backend.app.modules.payments.router import router as payments_router

        app: FastAPI = create_app()
        app.include_router(bookings_router, prefix="/api/v1")
        app.include_router(finance_router, prefix="/api/v1")
        app.include_router(payments_router, prefix="/api/v1")
        app.include_router(internal_marketplace_router, prefix="/api/v1")

        def _get_db():
            yield db

        app.dependency_overrides[get_db] = _get_db
        app.dependency_overrides[get_current_principal] = lambda: current_principal_holder["principal"]
        return TestClient(app)

    @staticmethod
    def _activate_therapist_via_stk(db: Session, principal: AuthenticatedPrincipal, receipt: str):
        finance = FinanceService()
        payments = PaymentService()
        checkout = finance.initiate_subscription_checkout(
            db, principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        ob = checkout["obligation"]
        init_res = payments.initiate_payment(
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
        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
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
        res = payments.process_mpesa_callback(db, cb_payload, raw_body=cb_payload.model_dump_json())
        assert res["status"] == "completed"
        alloc = db.execute(
            select(PaymentAllocation).where(PaymentAllocation.obligation_id == ob.id)
        ).scalar_one()
        return checkout["subscription"], alloc

    def test_t1_b_05_idempotent_booking_confirm_and_security_guards(self, db: Session, therapist):
        from backend.app.modules.bookings.service import BookingService
        from backend.app.modules.payments.schemas import ObligationCreateRequest
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        pro_principal, prof = therapist
        sub, _ = self._activate_therapist_via_stk(db, pro_principal, "RCP-M4-BOOK-SUB")

        client_u = User(
            id=uuid.uuid4(),
            email="client_m4@example.com",
            password_hash="hashed",
            account_status="active",
        )
        other_u = User(
            id=uuid.uuid4(),
            email="other_m4@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db.add_all([client_u, other_u])
        db.flush()

        client_p = AuthenticatedPrincipal(
            id=client_u.id,
            email=client_u.email,
            roles=["client"],
            account_status="active",
        )
        other_p = AuthenticatedPrincipal(
            id=other_u.id,
            email=other_u.email,
            roles=["client"],
            account_status="active",
        )

        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Therapy Session",
            description="60-min therapy",
            service_type="individual_therapy",
            duration_minutes=60,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(svc)
        db.flush()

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
        db.add(res)
        db.flush()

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
        db.add(booking)
        db.commit()

        # Settle booking via STK callback (auto-confirms booking & creates SessionModel)
        payments = PaymentService()
        ob = payments.create_obligation(
            db,
            client_p,
            ObligationCreateRequest(
                obligation_type="session_payment",
                target_type="session",
                target_id=booking.id,
                amount_due=Decimal("3000.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        init_res = payments.initiate_payment(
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
        cb_payload = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value=3000.0),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-M4-BOOK-1"),
                        ]
                    ),
                )
            )
        )
        assert payments.process_mpesa_callback(db, cb_payload, raw_body=cb_payload.model_dump_json())["status"] == "completed"
        db.refresh(booking)
        assert booking.status == "confirmed"

        holder = {"principal": client_p}
        tc = self._build_test_client(db, holder)

        # 1. T1-B-05: Owner calling /confirm on STK-settled confirmed booking returns 200 OK
        ok_resp = tc.post(
            f"/api/v1/bookings/{booking.id}/confirm",
            json={"payment_settlement_reference": "RCP-M4-BOOK-1"},
        )
        assert ok_resp.status_code == 200, ok_resp.text
        assert ok_resp.json()["data"]["status"] == "confirmed"
        assert ok_resp.json()["data"]["session_id"] is not None

        # 2. Non-owner calling /confirm on already-confirmed booking -> 403
        holder["principal"] = other_p
        non_owner_resp = tc.post(
            f"/api/v1/bookings/{booking.id}/confirm",
            json={"payment_settlement_reference": "RCP-M4-BOOK-1"},
        )
        assert non_owner_resp.status_code == 403

        # 3. Expired therapist subscription on already-confirmed booking -> 403 (M3 guard intact)
        holder["principal"] = client_p
        sub.current_period_start = now - timedelta(days=366)
        sub.current_period_end = now - timedelta(minutes=5)
        db.commit()
        expired_resp = tc.post(
            f"/api/v1/bookings/{booking.id}/confirm",
            json={"payment_settlement_reference": "RCP-M4-BOOK-1"},
        )
        assert expired_resp.status_code == 403

        # 4. Refunded payment on already-confirmed booking -> 402
        sub.status = "active"
        sub.current_period_end = now + timedelta(days=300)
        payment = db.get(Payment, init_res["payment_id"])
        payment.status = "refunded"
        db.commit()
        refunded_resp = tc.post(
            f"/api/v1/bookings/{booking.id}/confirm",
            json={"payment_settlement_reference": "RCP-M4-BOOK-1"},
        )
        assert refunded_resp.status_code == 402

        # 5. Direct service call with principal=None & require_verified_payment=True on unpaid booking -> 402
        unpaid_booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-{uuid.uuid4().hex[:8].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            start_time=now + timedelta(days=5),
            end_time=now + timedelta(days=5, hours=1),
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(unpaid_booking)
        db.commit()
        with pytest.raises(DomainException) as exc:
            BookingService(db).confirm_booking(
                unpaid_booking.id,
                "FORGED_REF",
                principal=None,
                require_verified_payment=True,
            )
        assert exc.value.status_code == 402

    def test_renewal_allocation_replay_does_not_reextend_subscription(self, db: Session, therapist):
        pro_principal, _ = therapist
        sub1, alloc1 = self._activate_therapist_via_stk(db, pro_principal, "RCP-M4-REN-1")
        end1 = sub1.current_period_end

        sub2, alloc2 = self._activate_therapist_via_stk(db, pro_principal, "RCP-M4-REN-2")
        assert sub2.id == sub1.id
        end2 = sub2.current_period_end
        assert end2 > end1
        assert sub2.payment_allocation_id == alloc2.id

        holder = {"principal": pro_principal}
        tc = self._build_test_client(db, holder)

        # Replay alloc1 via POST /finance/subscriptions/activate -> must NOT extend current_period_end!
        replay_resp = tc.post(
            "/api/v1/finance/subscriptions/activate",
            json={
                "plan_code": "therapist_annual_kes",
                "payment_allocation_id": str(alloc1.id),
            },
        )
        assert replay_resp.status_code == 200, replay_resp.text
        db.refresh(sub2)
        assert sub2.current_period_end == end2
        assert sub2.payment_allocation_id == alloc2.id

    def test_create_obligation_rejects_ghost_targets_and_invalid_types(self, db: Session, therapist):
        pro_principal, _ = therapist
        holder = {"principal": pro_principal}
        tc = self._build_test_client(db, holder)
        due = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()

        # Ghost session booking -> 404
        r_sess = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": str(uuid.uuid4()),
                "amount_due": "1000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_sess.status_code == 404, r_sess.text

        # Ghost programme -> 404
        r_prog = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(uuid.uuid4()),
                "amount_due": "1000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_prog.status_code == 404, r_prog.text

        # Unsupported target_type -> 422
        r_bad_type = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "top_up",
                "target_type": "wallet",
                "target_id": str(uuid.uuid4()),
                "amount_due": "1000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_bad_type.status_code == 422, r_bad_type.text

        # Mismatched obligation_type <-> target_type -> 422
        r_mismatch = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "session",
                "target_id": str(uuid.uuid4()),
                "amount_due": "1000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_mismatch.status_code == 422, r_mismatch.text

    def test_internal_marketplace_payment_allocated_rejects_refunded_payment(self, db: Session, therapist):
        from psychhub_db.models.marketplace import Enrolment, Programme

        _, prof = therapist
        learner_u = User(
            id=uuid.uuid4(),
            email="learner_m4_int@example.com",
            password_hash="hashed",
            account_status="active",
        )
        fin_u = User(
            id=uuid.uuid4(),
            email="fin_m4_int@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db.add_all([learner_u, fin_u])
        db.flush()

        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            slug=f"prog-m4-{uuid.uuid4().hex[:6]}",
            title="Paid Course",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("2500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=datetime.now(timezone.utc),
        )
        db.add(prog)
        db.flush()

        provider_id = db.scalar(select(PaymentProvider.id))
        ob = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=learner_u.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("2500.00"),
            amount_paid=Decimal("2500.00"),
            currency="KES",
            status="paid",
            due_date=datetime.now(timezone.utc) + timedelta(hours=2),
        )
        db.add(ob)
        db.flush()

        pay = Payment(
            id=uuid.uuid4(),
            payment_reference=f"PAY-REF-{uuid.uuid4().hex[:8].upper()}",
            provider_id=provider_id,
            payer_user_id=learner_u.id,
            obligation_id=ob.id,
            amount=Decimal("2500.00"),
            currency="KES",
            payment_purpose="programme_purchase",
            status="refunded",
        )
        db.add(pay)
        db.flush()

        alloc = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay.id,
            obligation_id=ob.id,
            allocated_amount=Decimal("2500.00"),
            currency="KES",
        )
        db.add(alloc)
        db.commit()

        fin_p = AuthenticatedPrincipal(
            id=fin_u.id,
            email=fin_u.email,
            roles=["finance_manager"],
            account_status="active",
        )
        tc = self._build_test_client(db, {"principal": fin_p})
        resp = tc.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            json={
                "payment_allocation_id": str(alloc.id),
                "financial_obligation_id": str(ob.id),
                "payment_transaction_id": str(pay.id),
                "payer_user_id": str(learner_u.id),
                "target_entity_type": "programme_enrolment",
                "target_entity_id": str(prog.id),
                "programme_id": str(prog.id),
                "allocated_amount": "2500.00",
                "currency": "KES",
            },
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["code"] == "UNVERIFIED_PAYMENT_ALLOCATION"
        enr = db.execute(
            select(Enrolment).where(Enrolment.user_id == learner_u.id, Enrolment.programme_id == prog.id)
        ).scalar_one_or_none()
        assert enr is None


class TestM4Iteration2ChallengeRegressions:
    """Regression suite covering all 8 M4 Iteration 1 Challenger findings."""

    def test_finding1_create_obligation_blocks_unsubscribed_or_expired_programme_and_booking(
        self, db: Session, therapist
    ):
        from psychhub_db.models.bookings import Booking
        from psychhub_db.models.marketplace import Programme
        from psychhub_db.models.professionals import ProfessionalService

        pro_p, prof = therapist
        client_u = User(
            id=uuid.uuid4(),
            email=f"cli_f1_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="hashed",
            account_status="active",
        )
        db.add(client_u)
        db.flush()
        client_p = AuthenticatedPrincipal(
            id=client_u.id, email=client_u.email, roles=["client"], account_status="active"
        )

        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            slug=f"prog-f1-{uuid.uuid4().hex[:6]}",
            title="Paid Gated Course",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=datetime.now(timezone.utc),
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Therapy",
            description="Therapy",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("2500.00"),
            currency="KES",
            is_active=True,
        )
        db.add_all([prog, svc])
        db.flush()

        now = datetime.now(timezone.utc)
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F1-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=2, minutes=50),
            price_snapshot=Decimal("2500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(booking)
        db.commit()

        tc = TestM4BatchCRemediationRegressions._build_test_client(db, {"principal": client_p})
        due = (now + timedelta(hours=2)).isoformat()

        # Absent subscription -> 403 for both programme and session
        r_prog_none = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(prog.id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_prog_none.status_code == 403, r_prog_none.text

        r_sess_none = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": str(booking.id),
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_sess_none.status_code == 403, r_sess_none.text

        # Expired subscription -> 403 for both programme and booking
        plan = db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="expired",
                current_period_start=now - timedelta(days=400),
                current_period_end=now - timedelta(days=35),
            )
        )
        db.commit()

        r_prog_exp = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(prog.id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_prog_exp.status_code == 403, r_prog_exp.text

        r_bk_exp = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "booking",
                "target_id": str(booking.id),
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_bk_exp.status_code == 403, r_bk_exp.text

    def test_finding2_confirm_booking_persists_under_per_request_get_db_session(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.app.api.dependencies.auth import get_current_principal
        from backend.app.api.dependencies.database import get_db
        from backend.app.factory import create_app
        from backend.app.modules.bookings.router import router as bookings_router
        from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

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
        LocalSession = sessionmaker(bind=engine)
        seed_db = LocalSession()

        now = datetime.now(timezone.utc)
        pro_u = User(id=uuid.uuid4(), email="pro_f2@example.com", password_hash="h", account_status="active")
        cli_u = User(id=uuid.uuid4(), email="cli_f2@example.com", password_hash="h", account_status="active")
        seed_db.add_all([pro_u, cli_u])
        seed_db.flush()

        prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_u.id,
            professional_title="Dr. F2",
            bio="Bio",
            default_hourly_rate=Decimal("2000.00"),
            currency="KES",
            is_published=True,
        )
        seed_db.add(prof)
        seed_db.flush()
        seed_db.add(
            ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorized_by_user_id=pro_u.id,
                authorization_status="authorized",
                expires_at=now + timedelta(days=180),
            )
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
        prov = PaymentProvider(id=uuid.uuid4(), code="mpesa_c2b", name="M-Pesa", is_active=True)
        seed_db.add_all([plan, prov])
        seed_db.flush()
        seed_db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Session",
            description="Session",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        seed_db.add(svc)
        seed_db.flush()

        res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=cli_u.id,
            service_id=svc.id,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=2, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        seed_db.add(res)
        seed_db.flush()

        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F2-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=cli_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res.id,
            start_time=res.start_time,
            end_time=now + timedelta(days=2, minutes=50),
            price_snapshot=Decimal("2000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        seed_db.add(booking)
        seed_db.flush()

        ob = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_u.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=booking.id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("2000.00"),
            currency="KES",
            status="paid",
            due_date=now + timedelta(hours=1),
        )
        pay = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-F2-001",
            provider_id=prov.id,
            payer_user_id=cli_u.id,
            obligation_id=ob.id,
            amount=Decimal("2000.00"),
            currency="KES",
            payment_purpose="session_payment",
            status="completed",
        )
        seed_db.add_all([ob, pay])
        seed_db.flush()
        seed_db.add(
            PaymentAllocation(
                id=uuid.uuid4(),
                payment_id=pay.id,
                obligation_id=ob.id,
                allocated_amount=Decimal("2000.00"),
                currency="KES",
            )
        )
        seed_db.commit()
        booking_id = booking.id
        cli_id = cli_u.id
        cli_email = cli_u.email
        seed_db.close()

        app: FastAPI = create_app()
        app.include_router(bookings_router, prefix="/api/v1")

        def _per_request_db():
            s = LocalSession()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _per_request_db
        app.dependency_overrides[get_current_principal] = lambda: AuthenticatedPrincipal(
            id=cli_id, email=cli_email, roles=["client"], account_status="active"
        )
        tc = TestClient(app)
        resp = tc.post(f"/api/v1/bookings/{booking_id}/confirm", json={})
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["status"] == "confirmed"

        # Fresh session MUST see committed Booking.status == "confirmed" and SessionModel
        verify_db = LocalSession()
        try:
            persisted_b = verify_db.get(Booking, booking_id)
            assert persisted_b is not None
            assert persisted_b.status == "confirmed"
            persisted_sess = verify_db.execute(
                select(SessionModel).where(SessionModel.booking_id == booking_id)
            ).scalar_one_or_none()
            assert persisted_sess is not None
        finally:
            verify_db.close()

    def test_finding3_mpesa_callback_rejects_subcent_amount_and_gateway_fee(
        self, db: Session, therapist
    ):
        pro_principal, _ = therapist
        finance = FinanceService()
        payments = PaymentService()
        checkout = finance.initiate_subscription_checkout(
            db, pro_principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        init_res = payments.initiate_payment(
            db,
            pro_principal,
            PaymentInitiateRequest(
                obligation_id=checkout["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cid = init_res["checkout_request_id"]

        # 1. Sub-cent underpayment "1999.996" and overpayment "2000.001" rejected with 422
        for bad_amt in ("1999.996", "2000.001"):
            cb = MpesaCallbackPayload(
                Body=MpesaStkCallbackBody(
                    stkCallback=MpesaStkCallback(
                        MerchantRequestID=init_res["merchant_request_id"],
                        CheckoutRequestID=cid,
                        ResultCode=0,
                        ResultDesc="Success",
                        CallbackMetadata=MpesaCallbackMetadata(
                            Item=[
                                MpesaCallbackMetadataItem(Name="Amount", Value=bad_amt),
                                MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value=f"RCP-{bad_amt}"),
                            ]
                        ),
                    )
                )
            )
            with pytest.raises(ValidationError):
                payments.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())

        # 2. Sub-cent GatewayFee "25.005" rejected with 422 and payment remains pending
        cb_bad_fee = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=cid,
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value="2000.00"),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-BAD-FEE"),
                            MpesaCallbackMetadataItem(Name="GatewayFee", Value="25.005"),
                        ]
                    ),
                )
            )
        )
        with pytest.raises(ValidationError):
            payments.process_mpesa_callback(db, cb_bad_fee, raw_body=cb_bad_fee.model_dump_json())

        p = db.get(Payment, init_res["payment_id"])
        assert p.status == "pending"

    def test_finding4_direct_callback_mid_fulfilment_exception_leaves_zero_dirty_rows(
        self, db: Session, therapist
    ):
        from unittest.mock import patch

        from backend.app.modules.finance.subscription_service import SubscriptionLifecycleService

        pro_principal, _ = therapist
        finance = FinanceService()
        payments = PaymentService()
        checkout = finance.initiate_subscription_checkout(
            db, pro_principal, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
        )
        init_res = payments.initiate_payment(
            db,
            pro_principal,
            PaymentInitiateRequest(
                obligation_id=checkout["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb = MpesaCallbackPayload(
            Body=MpesaStkCallbackBody(
                stkCallback=MpesaStkCallback(
                    MerchantRequestID=init_res["merchant_request_id"],
                    CheckoutRequestID=init_res["checkout_request_id"],
                    ResultCode=0,
                    ResultDesc="Success",
                    CallbackMetadata=MpesaCallbackMetadata(
                        Item=[
                            MpesaCallbackMetadataItem(Name="Amount", Value="2000.00"),
                            MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value="RCP-BOOM-F4"),
                        ]
                    ),
                )
            )
        )
        with patch.object(
            SubscriptionLifecycleService,
            "activate_or_renew_from_payment",
            side_effect=RuntimeError("boom_mid_fulfilment"),
        ):
            with pytest.raises(RuntimeError, match="boom_mid_fulfilment"):
                payments.process_mpesa_callback(db, cb, raw_body=cb.model_dump_json())

        # WITHOUT calling db.rollback() manually, caller session must have zero dirty flushed rows!
        p = db.get(Payment, init_res["payment_id"])
        assert p.status == "pending"
        assert p.provider_receipt_number is None
        assert db.scalars(select(PaymentAllocation)).all() == []

    def test_finding5_confirm_booking_rejects_expired_hold_with_competitor_409(
        self, db: Session, therapist
    ):
        from backend.app.core.exceptions import SlotUnavailableConflictError
        from backend.app.modules.bookings.service import BookingService
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        pro_principal, prof = therapist
        TestM4BatchCRemediationRegressions._activate_therapist_via_stk(db, pro_principal, "RCP-F5-SUB")

        c1 = User(id=uuid.uuid4(), email="c1_f5@example.com", password_hash="h", account_status="active")
        c2 = User(id=uuid.uuid4(), email="c2_f5@example.com", password_hash="h", account_status="active")
        admin_u = User(id=uuid.uuid4(), email="adm_f5@example.com", password_hash="h", account_status="active")
        db.add_all([c1, c2, admin_u])
        db.flush()

        free_svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Free Intro",
            description="Free",
            service_type="consultation",
            duration_minutes=30,
            price=Decimal("0.00"),
            currency="KES",
            is_active=True,
        )
        paid_svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Paid Session",
            description="Paid",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("2500.00"),
            currency="KES",
            is_active=True,
        )
        db.add_all([free_svc, paid_svc])
        db.flush()

        now = datetime.now(timezone.utc)
        # Case 1: Free booking with expired hold + competing confirmed reservation
        slot1_start = now + timedelta(days=3)
        expired_res1 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c1.id,
            service_id=free_svc.id,
            start_time=slot1_start,
            end_time=slot1_start + timedelta(minutes=40),
            expires_at=now - timedelta(minutes=5),
            status="expired",
        )
        comp_res1 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c2.id,
            service_id=free_svc.id,
            start_time=slot1_start,
            end_time=slot1_start + timedelta(minutes=40),
            expires_at=slot1_start + timedelta(minutes=30),
            status="confirmed",
        )
        db.add_all([expired_res1, comp_res1])
        db.flush()
        free_booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F5-FREE-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=free_svc.id,
            slot_reservation_id=expired_res1.id,
            start_time=slot1_start,
            end_time=slot1_start + timedelta(minutes=30),
            price_snapshot=Decimal("0.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(free_booking)

        # Case 2: Paid booking with expired hold + competing confirmed reservation, confirmed by admin
        slot2_start = now + timedelta(days=4)
        expired_res2 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c1.id,
            service_id=paid_svc.id,
            start_time=slot2_start,
            end_time=slot2_start + timedelta(minutes=60),
            expires_at=now - timedelta(minutes=5),
            status="expired",
        )
        comp_res2 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c2.id,
            service_id=paid_svc.id,
            start_time=slot2_start,
            end_time=slot2_start + timedelta(minutes=60),
            expires_at=slot2_start + timedelta(minutes=50),
            status="confirmed",
        )
        db.add_all([expired_res2, comp_res2])
        db.flush()
        paid_booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F5-PAID-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=paid_svc.id,
            slot_reservation_id=expired_res2.id,
            start_time=slot2_start,
            end_time=slot2_start + timedelta(minutes=50),
            price_snapshot=Decimal("2500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(paid_booking)
        db.commit()

        c1_p = AuthenticatedPrincipal(id=c1.id, email=c1.email, roles=["client"], account_status="active")
        adm_p = AuthenticatedPrincipal(id=admin_u.id, email=admin_u.email, roles=["admin"], account_status="active")

        tc_free = TestM4BatchCRemediationRegressions._build_test_client(db, {"principal": c1_p})
        r_free = tc_free.post(f"/api/v1/bookings/{free_booking.id}/confirm", json={})
        assert r_free.status_code == 409, r_free.text

        tc_adm = TestM4BatchCRemediationRegressions._build_test_client(db, {"principal": adm_p})
        r_adm = tc_adm.post(f"/api/v1/bookings/{paid_booking.id}/confirm", json={})
        assert r_adm.status_code == 409, r_adm.text

    def test_finding6_and_7_buffer_overlap_and_rejected_booking_not_resurrected(
        self, db: Session, therapist
    ):
        from backend.app.modules.bookings.payment_integration import (
            PaymentFulfilledEvent,
            PaymentFulfillmentOutcome,
            PaymentIntegrationService,
        )
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        _, prof = therapist
        c1 = User(id=uuid.uuid4(), email="c1_f6@example.com", password_hash="h", account_status="active")
        c2 = User(id=uuid.uuid4(), email="c2_f6@example.com", password_hash="h", account_status="active")
        db.add_all([c1, c2])
        db.flush()
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="50m Therapy",
            description="50m Therapy",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db.add(svc)
        db.flush()

        now = datetime.now(timezone.utc)
        t_start = now + timedelta(days=5)
        # Client 1 hold 10:00..11:00 (booking 10:00..10:50 + 10m buffer)
        res1 = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c1.id,
            service_id=svc.id,
            start_time=t_start,
            end_time=t_start + timedelta(minutes=60),
            expires_at=now - timedelta(minutes=2),
            status="expired",
        )
        # Competitor confirmed 10:55..11:55 (overlaps Client 1's 10m buffer, not booking.end_time)
        res_comp = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c2.id,
            service_id=svc.id,
            start_time=t_start + timedelta(minutes=55),
            end_time=t_start + timedelta(minutes=115),
            expires_at=t_start + timedelta(minutes=105),
            status="confirmed",
        )
        db.add_all([res1, res_comp])
        db.flush()
        b_buf = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F6-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res1.id,
            start_time=t_start,
            end_time=t_start + timedelta(minutes=50),
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )

        # Finding 7: Rejected booking on vacant slot must stay rejected!
        t_rej = now + timedelta(days=7)
        res_rej = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c1.id,
            service_id=svc.id,
            start_time=t_rej,
            end_time=t_rej + timedelta(minutes=60),
            expires_at=now + timedelta(minutes=10),
            status="released",
        )
        db.add_all([b_buf, res_rej])
        db.flush()
        b_rej = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F7-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res_rej.id,
            start_time=t_rej,
            end_time=t_rej + timedelta(minutes=50),
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="booking_request",
            status="rejected",
            cancellation_reason="Therapist declined",
        )
        db.add(b_rej)
        db.commit()

        integ = PaymentIntegrationService(db)
        out_buf = integ.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=b_buf.id,
                payment_reference="RCP-F6-BUF",
                amount=Decimal("3000.00"),
                currency="KES",
            )
        )
        assert out_buf.outcome == PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND
        db.refresh(b_buf)
        db.refresh(res1)
        assert b_buf.status == "payment_conflict_unallocated"
        assert res1.status == "expired"

        out_rej = integ.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=b_rej.id,
                payment_reference="RCP-F7-REJ",
                amount=Decimal("3000.00"),
                currency="KES",
            )
        )
        assert out_rej.outcome == PaymentFulfillmentOutcome.CASE_B_CONFLICT_REFUND
        db.refresh(b_rej)
        assert b_rej.status == "rejected"

    def test_finding8_partial_refund_orphaned_payment_and_mismatched_target_enrolment_rejected(
        self, db: Session, therapist
    ):
        from backend.app.modules.bookings.service import BookingService
        from backend.app.modules.payments.schemas import ObligationCreateRequest, RefundCreateRequest
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.marketplace import Enrolment, Programme
        from psychhub_db.models.professionals import ProfessionalService

        pro_p, prof = therapist
        TestM4BatchCRemediationRegressions._activate_therapist_via_stk(db, pro_p, "RCP-F8-SUB")

        l1 = User(id=uuid.uuid4(), email="l1_f8@example.com", password_hash="h", account_status="active")
        l2 = User(id=uuid.uuid4(), email="l2_f8@example.com", password_hash="h", account_status="active")
        fin_u = User(id=uuid.uuid4(), email="fin_f8@example.com", password_hash="h", account_status="active")
        db.add_all([l1, l2, fin_u])
        db.flush()

        l1_p = AuthenticatedPrincipal(id=l1.id, email=l1.email, roles=["client"], account_status="active")
        fin_p = AuthenticatedPrincipal(id=fin_u.id, email=fin_u.email, roles=["finance_manager"], account_status="active")

        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof.id,
            slug=f"prog-f8-{uuid.uuid4().hex[:6]}",
            title="Paid Programme F8",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("4000.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=datetime.now(timezone.utc),
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Therapy F8",
            description="Therapy F8",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("2500.00"),
            currency="KES",
            is_active=True,
        )
        db.add_all([prog, svc])
        db.flush()

        # Enrolment belonging to l2
        l2_enr = Enrolment(
            id=uuid.uuid4(),
            user_id=l2.id,
            programme_id=prog.id,
            enrolment_type="paid",
            status="pending_payment",
        )
        db.add(l2_enr)

        # Paid programme settled for l1, then partially refunded (1000 of 4000)
        provider_id = db.scalar(select(PaymentProvider.id))
        now = datetime.now(timezone.utc)
        ob_prog = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=l1.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=prog.id,
            amount_due=Decimal("4000.00"),
            amount_paid=Decimal("4000.00"),
            currency="KES",
            status="paid",
            due_date=now + timedelta(hours=2),
        )
        pay_prog = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-F8-PROG",
            provider_id=provider_id,
            payer_user_id=l1.id,
            obligation_id=ob_prog.id,
            provider_receipt_number="RCP-F8-PROG",
            amount=Decimal("4000.00"),
            currency="KES",
            payment_purpose="programme_purchase",
            status="completed",
        )
        db.add_all([ob_prog, pay_prog])
        db.flush()
        alloc_prog = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay_prog.id,
            obligation_id=ob_prog.id,
            allocated_amount=Decimal("4000.00"),
            currency="KES",
        )
        db.add(alloc_prog)
        db.commit()

        tc_fin = TestM4BatchCRemediationRegressions._build_test_client(db, {"principal": fin_p})

        # 1. Cross-user target_entity_id Enrolment belonging to l2 rejected with 422
        r_mismatch = tc_fin.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            json={
                "payment_allocation_id": str(alloc_prog.id),
                "financial_obligation_id": str(ob_prog.id),
                "payer_user_id": str(l1.id),
                "target_entity_type": "programme_enrolment",
                "target_entity_id": str(l2_enr.id),
                "allocated_amount": "4000.00",
                "currency": "KES",
            },
        )
        assert r_mismatch.status_code == 422, r_mismatch.text

        # 2. Partial refund on programme allocation -> payment-allocated rejected with 422
        pay_svc = PaymentService()
        pay_svc.create_refund(
            db,
            fin_p,
            RefundCreateRequest(
                payment_id=pay_prog.id,
                payment_allocation_id=alloc_prog.id,
                amount=Decimal("1000.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial refund test",
            ),
        )
        r_partial = tc_fin.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            json={
                "payment_allocation_id": str(alloc_prog.id),
                "financial_obligation_id": str(ob_prog.id),
                "payer_user_id": str(l1.id),
                "target_entity_type": "programme_enrolment",
                "target_entity_id": str(prog.id),
                "programme_id": str(prog.id),
                "allocated_amount": "4000.00",
                "currency": "KES",
            },
        )
        assert r_partial.status_code == 422, r_partial.text

        # 3. Orphaned PaymentAllocation (payment is None in non-FK SQLite) rejected with 422
        from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
        from backend.app.modules.marketplace.schemas import PaymentAllocationEventPayload

        nofk_engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=nofk_engine)
        NoFkSession = sessionmaker(bind=nofk_engine)
        nofk_db = NoFkSession()
        try:
            nofk_pro = User(id=uuid.uuid4(), email="pro_nofk@example.com", password_hash="h", account_status="active")
            nofk_l1 = User(id=uuid.uuid4(), email="l1_nofk@example.com", password_hash="h", account_status="active")
            nofk_db.add_all([nofk_pro, nofk_l1])
            nofk_db.flush()
            nofk_prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=nofk_pro.id,
                professional_title="Dr. NoFK",
                bio="Bio",
                default_hourly_rate=Decimal("2000.00"),
                currency="KES",
                is_published=True,
            )
            nofk_db.add(nofk_prof)
            nofk_db.flush()
            nofk_prog = Programme(
                id=uuid.uuid4(),
                creator_profile_id=nofk_prof.id,
                slug=f"prog-nofk-{uuid.uuid4().hex[:6]}",
                title="Orphan Test Programme",
                summary="Summary",
                description="Description",
                pricing_type="paid",
                price=Decimal("4000.00"),
                currency="KES",
                difficulty_level="beginner",
                publication_status="published",
                published_at=now,
            )
            nofk_db.add(nofk_prog)
            nofk_db.flush()
            ob_orph = FinancialObligation(
                id=uuid.uuid4(),
                debtor_user_id=nofk_l1.id,
                obligation_type="programme_purchase",
                target_type="programme",
                target_id=nofk_prog.id,
                amount_due=Decimal("4000.00"),
                amount_paid=Decimal("4000.00"),
                currency="KES",
                status="paid",
                due_date=now + timedelta(hours=2),
            )
            nofk_db.add(ob_orph)
            nofk_db.flush()
            orph_alloc = PaymentAllocation(
                id=uuid.uuid4(),
                payment_id=uuid.uuid4(),
                obligation_id=ob_orph.id,
                allocated_amount=Decimal("4000.00"),
                currency="KES",
            )
            nofk_db.add(orph_alloc)
            nofk_db.commit()

            with pytest.raises(DomainException) as orph_exc:
                MarketplaceEnrolmentService.process_payment_allocation_event(
                    nofk_db,
                    PaymentAllocationEventPayload(
                        payment_allocation_id=orph_alloc.id,
                        financial_obligation_id=ob_orph.id,
                        payer_user_id=nofk_l1.id,
                        target_entity_type="programme_enrolment",
                        target_entity_id=nofk_prog.id,
                        programme_id=nofk_prog.id,
                        allocated_amount=Decimal("4000.00"),
                        currency="KES",
                    ),
                )
            assert orph_exc.value.status_code == 422
            assert orph_exc.value.code == "UNVERIFIED_PAYMENT_ALLOCATION"
        finally:
            nofk_db.close()

        # 4. Partial refund on booking -> confirm_booking rejected with 402
        res_bk = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=l1.id,
            service_id=svc.id,
            start_time=now + timedelta(days=6),
            end_time=now + timedelta(days=6, minutes=60),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db.add(res_bk)
        db.flush()
        bk = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-F8-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=l1.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res_bk.id,
            start_time=res_bk.start_time,
            end_time=res_bk.start_time + timedelta(minutes=50),
            price_snapshot=Decimal("2500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(bk)
        db.flush()
        ob_bk = pay_svc.create_obligation(
            db,
            l1_p,
            ObligationCreateRequest(
                obligation_type="session_payment",
                target_type="session",
                target_id=bk.id,
                amount_due=Decimal("2500.00"),
                currency="KES",
                due_date=now + timedelta(hours=1),
            ),
        )
        pay_bk = Payment(
            id=uuid.uuid4(),
            payment_reference="PAY-F8-BK",
            provider_id=provider_id,
            payer_user_id=l1.id,
            obligation_id=ob_bk.id,
            provider_receipt_number="RCP-F8-BK",
            amount=Decimal("2500.00"),
            currency="KES",
            payment_purpose="session_payment",
            status="completed",
        )
        db.add(pay_bk)
        db.flush()
        alloc_bk = PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay_bk.id,
            obligation_id=ob_bk.id,
            allocated_amount=Decimal("2500.00"),
            currency="KES",
        )
        ob_bk.amount_paid = Decimal("2500.00")
        ob_bk.status = "paid"
        db.add(alloc_bk)
        db.commit()

        pay_svc.create_refund(
            db,
            fin_p,
            RefundCreateRequest(
                payment_id=pay_bk.id,
                payment_allocation_id=alloc_bk.id,
                amount=Decimal("500.00"),
                currency="KES",
                refund_type="partial",
                reason="Partial booking refund test",
            ),
        )

        with pytest.raises(DomainException) as exc:
            BookingService(db).confirm_booking(
                bk.id,
                "PAY-F8-BK",
                principal=l1_p,
                require_verified_payment=True,
            )
        assert exc.value.status_code == 402
        assert exc.value.code == "PAYMENT_REQUIRED_FOR_BOOKING_CONFIRMATION"

    def test_r3_t1_b_05_full_flow_and_booking_mutations_persist_under_per_request_get_db(self):
        """Iteration 3 Regression: full T1-B-05 HTTP sequence & booking mutations persist across per-request SessionLocal()."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.app.api.dependencies.auth import get_current_principal
        from backend.app.api.dependencies.database import get_db
        from backend.app.core.config import get_settings
        from backend.app.factory import create_app
        from backend.app.modules.bookings.router import availability_router, router as bookings_router
        from backend.app.modules.payments.router import router as payments_router
        from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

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
        LocalSession = sessionmaker(bind=engine)
        seed_db = LocalSession()

        now = datetime.now(timezone.utc)
        pro_u = User(id=uuid.uuid4(), email="pro_r3_1@example.com", password_hash="h", account_status="active")
        cli_u = User(id=uuid.uuid4(), email="cli_r3_1@example.com", password_hash="h", account_status="active")
        seed_db.add_all([pro_u, cli_u])
        seed_db.flush()

        prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_u.id,
            professional_title="Dr. R3",
            bio="Bio",
            default_hourly_rate=Decimal("2500.00"),
            currency="KES",
            is_published=True,
        )
        seed_db.add(prof)
        seed_db.flush()
        seed_db.add(
            ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorized_by_user_id=pro_u.id,
                authorization_status="authorized",
                expires_at=now + timedelta(days=180),
            )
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
        seed_db.add_all([plan, prov])
        seed_db.flush()
        seed_db.add(
            ProfessionalSubscription(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
            )
        )
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Session R3",
            description="Session R3",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("2500.00"),
            currency="KES",
            is_active=True,
        )
        seed_db.add(svc)
        seed_db.commit()
        prof_id = prof.id
        svc_id = svc.id
        pro_p = AuthenticatedPrincipal(
            id=pro_u.id, email=pro_u.email, roles=["professional"], account_status="active"
        )
        cli_p = AuthenticatedPrincipal(
            id=cli_u.id, email=cli_u.email, roles=["client"], account_status="active"
        )
        seed_db.close()

        app: FastAPI = create_app()
        app.include_router(bookings_router, prefix="/api/v1")
        app.include_router(availability_router, prefix="/api/v1")
        app.include_router(payments_router, prefix="/api/v1")

        def _per_request_db():
            s = LocalSession()
            try:
                yield s
            finally:
                s.close()

        holder = {"principal": cli_p}
        app.dependency_overrides[get_db] = _per_request_db
        app.dependency_overrides[get_current_principal] = lambda: holder["principal"]
        tc = TestClient(app)

        # 1. Full T1-B-05 HTTP sequence across separate per-request SessionLocal() sessions
        slot1 = (now + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
        res_resp = tc.post(
            "/api/v1/bookings/reserve",
            json={
                "professional_profile_id": str(prof_id),
                "service_id": str(svc_id),
                "start_time": slot1.isoformat(),
            },
        )
        assert res_resp.status_code == 201, res_resp.text
        booking_id = res_resp.json()["data"]["booking_id"]

        obl_resp = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": booking_id,
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": (now + timedelta(hours=2)).isoformat(),
            },
        )
        assert obl_resp.status_code == 201, obl_resp.text
        obl_id = obl_resp.json()["data"]["id"]

        init_resp = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": obl_id,
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        )
        assert init_resp.status_code == 202, init_resp.text
        init_data = init_resp.json()["data"]

        cb_payload = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": init_data["merchant_request_id"],
                    "CheckoutRequestID": init_data["checkout_request_id"],
                    "ResultCode": 0,
                    "ResultDesc": "Success",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": 2500.0},
                            {"Name": "MpesaReceiptNumber", "Value": f"RCP-R3-{uuid.uuid4().hex[:8]}"},
                        ]
                    },
                }
            }
        }
        configured_secret = get_settings().mpesa.webhook_secret
        cb_params = {"secret": configured_secret.get_secret_value()} if configured_secret else {}
        cb_resp = tc.post("/api/v1/payments/mpesa/callback", params=cb_params, json=cb_payload)
        assert cb_resp.status_code == 200, cb_resp.text

        conf_resp = tc.post(f"/api/v1/bookings/{booking_id}/confirm", json={})
        assert conf_resp.status_code == 200, conf_resp.text
        assert conf_resp.json()["data"]["status"] == "confirmed"
        assert conf_resp.json()["data"]["session_id"] is not None

        # 2. Booking request + accept + cancel also persist across fresh SessionLocal() sessions
        slot2 = (now + timedelta(days=5)).replace(hour=14, minute=0, second=0, microsecond=0)
        req_resp = tc.post(
            "/api/v1/bookings/request",
            json={
                "professional_profile_id": str(prof_id),
                "service_id": str(svc_id),
                "requested_start_time": slot2.isoformat(),
                "client_note": "Afternoon slot preferred.",
            },
        )
        assert req_resp.status_code == 201, req_resp.text
        req_id = req_resp.json()["data"]["id"]

        holder["principal"] = pro_p
        acc_resp = tc.post(f"/api/v1/bookings/{req_id}/accept", json={})
        assert acc_resp.status_code == 200, acc_resp.text
        assert acc_resp.json()["data"]["status"] == "approved"

        holder["principal"] = cli_p
        canc_resp = tc.post(
            f"/api/v1/bookings/{req_id}/cancel",
            json={"cancellation_reason": "Schedule changed unexpectedly."},
        )
        assert canc_resp.status_code == 200, canc_resp.text
        assert canc_resp.json()["data"]["status"] == "cancelled"

        verify_db = LocalSession()
        try:
            persisted_b1 = verify_db.get(Booking, uuid.UUID(booking_id))
            assert persisted_b1 is not None and persisted_b1.status == "confirmed"
            persisted_res1 = verify_db.get(SlotReservation, persisted_b1.slot_reservation_id)
            assert persisted_res1 is not None and persisted_res1.status == "confirmed"
            persisted_sess1 = verify_db.execute(
                select(SessionModel).where(SessionModel.booking_id == persisted_b1.id)
            ).scalar_one_or_none()
            assert persisted_sess1 is not None

            persisted_b2 = verify_db.get(Booking, uuid.UUID(req_id))
            assert persisted_b2 is not None and persisted_b2.status == "cancelled"
        finally:
            verify_db.close()

    def test_r3_confirm_booking_slot_reservation_none_blocks_competitor_and_creates_reservation(
        self, db: Session, therapist
    ):
        """Iteration 3 Regression: confirm_booking with slot_reservation_id=None checks competitors (409) and creates confirmed SlotReservation when free (200)."""
        from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        pro_p, prof = therapist
        TestM4BatchCRemediationRegressions._activate_therapist_via_stk(db, pro_p, "RCP-R3-NONE-SUB")

        c1 = User(id=uuid.uuid4(), email="c1_r3_none@example.com", password_hash="h", account_status="active")
        c2 = User(id=uuid.uuid4(), email="c2_r3_none@example.com", password_hash="h", account_status="active")
        db.add_all([c1, c2])
        db.flush()

        free_svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Free Intro R3",
            description="Free Intro R3",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("0.00"),
            currency="KES",
            is_active=True,
        )
        db.add(free_svc)
        db.flush()

        now = datetime.now(timezone.utc)
        # Case A: slot_reservation_id is None, competitor holds confirmed slot overlapping buffer (T+55m..T+115m)
        t_busy = now + timedelta(days=4)
        comp_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=c2.id,
            service_id=free_svc.id,
            start_time=t_busy + timedelta(minutes=55),
            end_time=t_busy + timedelta(minutes=115),
            expires_at=t_busy + timedelta(minutes=115),
            status="confirmed",
        )
        busy_booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-R3-BUSY-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=free_svc.id,
            slot_reservation_id=None,
            start_time=t_busy,
            end_time=t_busy + timedelta(minutes=50),
            price_snapshot=Decimal("0.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        # Case B: slot_reservation_id is None, slot is completely free
        t_free = now + timedelta(days=6)
        free_booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-R3-FREE-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=c1.id,
            professional_profile_id=prof.id,
            service_id=free_svc.id,
            slot_reservation_id=None,
            start_time=t_free,
            end_time=t_free + timedelta(minutes=50),
            price_snapshot=Decimal("0.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add_all([comp_res, busy_booking, free_booking])
        db.commit()

        c1_p = AuthenticatedPrincipal(id=c1.id, email=c1.email, roles=["client"], account_status="active")
        tc = TestM4BatchCRemediationRegressions._build_test_client(db, {"principal": c1_p})

        r_conflict = tc.post(f"/api/v1/bookings/{busy_booking.id}/confirm", json={})
        assert r_conflict.status_code == 409, r_conflict.text
        db.refresh(busy_booking)
        assert busy_booking.status == "pending_payment"
        assert busy_booking.slot_reservation_id is None
        assert db.execute(
            select(SessionModel).where(SessionModel.booking_id == busy_booking.id)
        ).scalar_one_or_none() is None

        r_ok = tc.post(f"/api/v1/bookings/{free_booking.id}/confirm", json={})
        assert r_ok.status_code == 200, r_ok.text
        assert r_ok.json()["data"]["status"] == "confirmed"
        db.refresh(free_booking)
        assert free_booking.status == "confirmed"
        assert free_booking.slot_reservation_id is not None
        created_res = db.get(SlotReservation, free_booking.slot_reservation_id)
        assert created_res is not None
        assert created_res.status == "confirmed"
        res_end = (
            created_res.end_time.replace(tzinfo=timezone.utc)
            if created_res.end_time.tzinfo is None
            else created_res.end_time.astimezone(timezone.utc)
        )
        expected_end = t_free + timedelta(minutes=60)  # 50m session + 10m default buffer
        assert abs((res_end - expected_end).total_seconds()) < 1


class TestM4Iteration4DuplicateSettlementRegressions:
    """Regression suite for M4 Iteration 4 duplicate obligation / double-payment / double-earnings fixes."""

    @staticmethod
    def _build_per_request_env():
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.app.api.dependencies.auth import get_current_principal
        from backend.app.api.dependencies.database import get_db
        from backend.app.factory import create_app
        from backend.app.modules.bookings.router import availability_router, router as bookings_router
        from backend.app.modules.finance.router import router as finance_router
        from backend.app.modules.marketplace.router import (
            internal_marketplace_router,
            public_programmes_router,
        )
        from backend.app.modules.payments.router import router as payments_router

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
        LocalSession = sessionmaker(bind=engine)

        app: FastAPI = create_app()
        app.include_router(bookings_router, prefix="/api/v1")
        app.include_router(availability_router, prefix="/api/v1")
        app.include_router(finance_router, prefix="/api/v1")
        app.include_router(payments_router, prefix="/api/v1")
        app.include_router(public_programmes_router, prefix="/api/v1")
        app.include_router(internal_marketplace_router, prefix="/api/v1")

        def _per_request_db():
            s = LocalSession()
            try:
                yield s
            finally:
                s.close()

        holder: dict = {"principal": None}
        app.dependency_overrides[get_db] = _per_request_db
        app.dependency_overrides[get_current_principal] = lambda: holder["principal"]
        return LocalSession, TestClient(app), holder

    @staticmethod
    def _seed_therapist_and_client(LocalSession, *, service_price=Decimal("2500.00")):
        from psychhub_db.models.professionals import ProfessionalService

        now = datetime.now(timezone.utc)
        s = LocalSession()
        try:
            pro_u = User(
                id=uuid.uuid4(),
                email=f"pro_m4r4_{uuid.uuid4().hex[:6]}@example.com",
                password_hash="h",
                account_status="active",
            )
            cli_u = User(
                id=uuid.uuid4(),
                email=f"cli_m4r4_{uuid.uuid4().hex[:6]}@example.com",
                password_hash="h",
                account_status="active",
            )
            s.add_all([pro_u, cli_u])
            s.flush()

            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=pro_u.id,
                professional_title="Dr. M4R4",
                bio="Bio",
                default_hourly_rate=service_price,
                currency="KES",
                is_published=True,
            )
            s.add(prof)
            s.flush()
            s.add(
                ProfessionalAuthorization(
                    id=uuid.uuid4(),
                    professional_profile_id=prof.id,
                    authorized_by_user_id=pro_u.id,
                    authorization_status="authorized",
                    expires_at=now + timedelta(days=180),
                )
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
            s.add_all([plan, prov])
            s.flush()
            s.add(
                ProfessionalSubscription(
                    id=uuid.uuid4(),
                    professional_profile_id=prof.id,
                    plan_id=plan.id,
                    status="active",
                    current_period_start=now - timedelta(days=1),
                    current_period_end=now + timedelta(days=364),
                )
            )
            svc = ProfessionalService(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                title="Therapy M4R4",
                description="Therapy M4R4",
                service_type="individual_therapy",
                duration_minutes=50,
                price=service_price,
                currency="KES",
                is_active=True,
            )
            s.add(svc)
            s.commit()

            pro_p = AuthenticatedPrincipal(
                id=pro_u.id, email=pro_u.email, roles=["professional"], account_status="active"
            )
            cli_p = AuthenticatedPrincipal(
                id=cli_u.id, email=cli_u.email, roles=["client", "learner"], account_status="active"
            )
            return pro_p, cli_p, prof.id, svc.id
        finally:
            s.close()

    @staticmethod
    def _post_callback(tc, checkout_request_id: str, merchant_request_id: str, amount: float, receipt: str):
        from backend.app.core.config import get_settings

        cb_payload = {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": merchant_request_id,
                    "CheckoutRequestID": checkout_request_id,
                    "ResultCode": 0,
                    "ResultDesc": "Success",
                    "CallbackMetadata": {
                        "Item": [
                            {"Name": "Amount", "Value": amount},
                            {"Name": "MpesaReceiptNumber", "Value": receipt},
                        ]
                    },
                }
            }
        }
        configured_secret = get_settings().mpesa.webhook_secret
        cb_params = {"secret": configured_secret.get_secret_value()} if configured_secret else {}
        return tc.post("/api/v1/payments/mpesa/callback", params=cb_params, json=cb_payload)

    def test_programme_duplicate_obligation_and_double_callback_settlement_blocked(self):
        from backend.app.core.exceptions import ConflictError
        from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
        from backend.app.modules.marketplace.schemas import PaymentAllocationEventPayload
        from psychhub_db.models.finance import LedgerTransaction
        from psychhub_db.models.marketplace import Enrolment, Programme
        from psychhub_db.models.payments import ProfessionalEarning, ProviderEvent

        LocalSession, tc, holder = self._build_per_request_env()
        pro_p, cli_p, prof_id, _ = self._seed_therapist_and_client(LocalSession)
        now = datetime.now(timezone.utc)

        s = LocalSession()
        prog1 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_id,
            slug=f"prog-m4r4-1-{uuid.uuid4().hex[:6]}",
            title="Paid Programme 1",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        prog2 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_id,
            slug=f"prog-m4r4-2-{uuid.uuid4().hex[:6]}",
            title="Paid Programme 2",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        prog3 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_id,
            slug=f"prog-m4r4-3-{uuid.uuid4().hex[:6]}",
            title="Paid Programme 3 Race",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        s.add_all([prog1, prog2, prog3])
        s.commit()
        p1_id, p1_slug, p2_id, p3_id = prog1.id, prog1.slug, prog2.id, prog3.id
        s.close()

        holder["principal"] = cli_p
        due = (now + timedelta(hours=2)).isoformat()

        # Layer 1A: /checkout followed by /payments/obligations yields single open obligation
        chk1 = tc.post(f"/api/v1/programmes/{p1_slug}/checkout")
        assert chk1.status_code == 201, chk1.text
        obl_chk_id = chk1.json()["financial_obligation_id"]

        obl1_after_chk = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(p1_id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl1_after_chk.status_code == 201, obl1_after_chk.text
        assert obl1_after_chk.json()["data"]["id"] == obl_chk_id

        # Layer 1B: /payments/obligations twice on prog2 reuses single obligation, and after settlement -> 409
        r_p2_a = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(p2_id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        r_p2_b = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(p2_id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_p2_a.status_code == 201 and r_p2_b.status_code == 201
        assert r_p2_b.json()["data"]["id"] == r_p2_a.json()["data"]["id"]

        init_p2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": r_p2_a.json()["data"]["id"],
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "1500.00",
                "currency": "KES",
            },
        ).json()["data"]
        cb_p2 = self._post_callback(
            tc, init_p2["checkout_request_id"], init_p2["merchant_request_id"], 1500.0, "RCP-P2-SETTLE"
        )
        assert cb_p2.status_code == 200, cb_p2.text

        r_p2_after = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(p2_id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert r_p2_after.status_code == 409, r_p2_after.text

        # Layer 2: Pre-seed TWO pending obligations for prog3 (race simulation)
        s = LocalSession()
        ob_race_1 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_p.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=p3_id,
            amount_due=Decimal("1500.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=2),
        )
        ob_race_2 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_p.id,
            obligation_type="programme_purchase",
            target_type="programme",
            target_id=p3_id,
            amount_due=Decimal("1500.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=2),
        )
        s.add_all([ob_race_1, ob_race_2])
        s.commit()
        ob_r1_id, ob_r2_id = ob_race_1.id, ob_race_2.id
        s.close()

        init_r1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_r1_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "1500.00",
                "currency": "KES",
            },
        ).json()["data"]
        init_r2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_r2_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "1500.00",
                "currency": "KES",
            },
        ).json()["data"]

        cb_r1 = self._post_callback(
            tc, init_r1["checkout_request_id"], init_r1["merchant_request_id"], 1500.0, "RCP-P3-RACE-A"
        )
        assert cb_r1.status_code == 200, cb_r1.text

        cb_r2 = self._post_callback(
            tc, init_r2["checkout_request_id"], init_r2["merchant_request_id"], 1500.0, "RCP-P3-RACE-B"
        )
        assert cb_r2.status_code == 409, cb_r2.text

        verify_db = LocalSession()
        try:
            p1_obs = verify_db.scalars(
                select(FinancialObligation).where(
                    FinancialObligation.debtor_user_id == cli_p.id,
                    FinancialObligation.target_id == p1_id,
                )
            ).all()
            assert len(p1_obs) == 1

            p2_obs = verify_db.scalars(
                select(FinancialObligation).where(
                    FinancialObligation.debtor_user_id == cli_p.id,
                    FinancialObligation.target_id == p2_id,
                )
            ).all()
            assert len(p2_obs) == 1

            allocs = verify_db.scalars(
                select(PaymentAllocation).where(PaymentAllocation.obligation_id.in_([ob_r1_id, ob_r2_id]))
            ).all()
            assert len(allocs) == 1

            earnings = verify_db.scalars(
                select(ProfessionalEarning).where(
                    ProfessionalEarning.source_type == "programme",
                    ProfessionalEarning.source_id == p3_id,
                )
            ).all()
            assert len(earnings) == 1
            assert earnings[0].net_earning == Decimal("1350.00")

            comm_txns = verify_db.scalars(
                select(LedgerTransaction).where(
                    LedgerTransaction.transaction_reference.in_(
                        ["TXN-COMM-RCP-P3-RACE-A", "TXN-COMM-RCP-P3-RACE-B"]
                    )
                )
            ).all()
            assert len(comm_txns) == 1

            pay_r2 = verify_db.get(Payment, uuid.UUID(init_r2["payment_id"]))
            assert pay_r2 is not None and pay_r2.status == "pending"
            ob_r2 = verify_db.get(FinancialObligation, ob_r2_id)
            assert ob_r2 is not None and ob_r2.status == "pending"
            pe_r2 = verify_db.execute(
                select(ProviderEvent).where(ProviderEvent.event_id == init_r2["checkout_request_id"])
            ).scalar_one_or_none()
            assert pe_r2 is None

            # Direct Layer 2 downstream guard: replay same allocation -> 200 idempotent; distinct allocation -> 409
            same_res = MarketplaceEnrolmentService.process_payment_allocation_event(
                verify_db,
                PaymentAllocationEventPayload(
                    payment_allocation_id=allocs[0].id,
                    financial_obligation_id=ob_r1_id,
                    payer_user_id=cli_p.id,
                    target_entity_id=p3_id,
                    programme_id=p3_id,
                    allocated_amount=Decimal("1500.00"),
                    currency="KES",
                ),
                commit=False,
            )
            assert same_res.status == "active"
            assert "Idempotent fulfilment" in same_res.message

            pay_fake = Payment(
                id=uuid.uuid4(),
                payment_reference="PAY-P3-DISTINCT",
                provider_id=pay_r2.provider_id,
                payer_user_id=cli_p.id,
                obligation_id=ob_r2_id,
                amount=Decimal("1500.00"),
                currency="KES",
                payment_purpose="programme_purchase",
                status="completed",
                provider_receipt_number="RCP-P3-DISTINCT",
            )
            verify_db.add(pay_fake)
            verify_db.flush()
            alloc_fake = PaymentAllocation(
                id=uuid.uuid4(),
                payment_id=pay_fake.id,
                obligation_id=ob_r2_id,
                allocated_amount=Decimal("1500.00"),
                currency="KES",
            )
            verify_db.add(alloc_fake)
            verify_db.flush()

            with pytest.raises(ConflictError):
                MarketplaceEnrolmentService.process_payment_allocation_event(
                    verify_db,
                    PaymentAllocationEventPayload(
                        payment_allocation_id=alloc_fake.id,
                        financial_obligation_id=ob_r2_id,
                        payer_user_id=cli_p.id,
                        target_entity_id=p3_id,
                        programme_id=p3_id,
                        allocated_amount=Decimal("1500.00"),
                        currency="KES",
                    ),
                    commit=False,
                )
        finally:
            verify_db.close()

    def test_booking_duplicate_obligation_and_double_callback_settlement_blocked(self):
        from backend.app.core.exceptions import ConflictError
        from backend.app.modules.bookings.payment_integration import (
            PaymentFulfilledEvent,
            PaymentFulfillmentOutcome,
            PaymentIntegrationService,
        )
        from psychhub_db.models.bookings import SessionModel
        from psychhub_db.models.finance import LedgerTransaction
        from psychhub_db.models.payments import ProfessionalEarning, ProviderEvent

        LocalSession, tc, holder = self._build_per_request_env()
        pro_p, cli_p, prof_id, svc_id = self._seed_therapist_and_client(
            LocalSession, service_price=Decimal("2500.00")
        )
        now = datetime.now(timezone.utc)
        due = (now + timedelta(hours=2)).isoformat()

        # 1. Reserved booking: duplicate /payments/obligations across session vs booking aliases
        holder["principal"] = cli_p
        slot1 = (now + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
        res_resp = tc.post(
            "/api/v1/bookings/reserve",
            json={
                "professional_profile_id": str(prof_id),
                "service_id": str(svc_id),
                "start_time": slot1.isoformat(),
            },
        )
        assert res_resp.status_code == 201, res_resp.text
        b1_id = res_resp.json()["data"]["booking_id"]

        obl_s = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": b1_id,
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        obl_b = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "booking",
                "target_id": b1_id,
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_s.status_code == 201 and obl_b.status_code == 201
        assert obl_b.json()["data"]["id"] == obl_s.json()["data"]["id"]

        init_b1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": obl_s.json()["data"]["id"],
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).json()["data"]
        cb_b1 = self._post_callback(
            tc, init_b1["checkout_request_id"], init_b1["merchant_request_id"], 2500.0, "RCP-BK1-OK"
        )
        assert cb_b1.status_code == 200, cb_b1.text

        obl_after = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": b1_id,
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_after.status_code == 409, obl_after.text

        # 2. Request -> Accept booking + Layer 2 two-pending-obligations race simulation
        slot2 = (now + timedelta(days=5)).replace(hour=14, minute=0, second=0, microsecond=0)
        req_resp = tc.post(
            "/api/v1/bookings/request",
            json={
                "professional_profile_id": str(prof_id),
                "service_id": str(svc_id),
                "requested_start_time": slot2.isoformat(),
            },
        )
        assert req_resp.status_code == 201, req_resp.text
        b2_id = uuid.UUID(req_resp.json()["data"]["id"])

        holder["principal"] = pro_p
        acc_resp = tc.post(f"/api/v1/bookings/{b2_id}/accept", json={})
        assert acc_resp.status_code == 200, acc_resp.text

        s = LocalSession()
        ob_bk_1 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_p.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=b2_id,
            amount_due=Decimal("2500.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=2),
        )
        ob_bk_2 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_p.id,
            obligation_type="session_payment",
            target_type="booking",
            target_id=b2_id,
            amount_due=Decimal("2500.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=2),
        )
        s.add_all([ob_bk_1, ob_bk_2])
        s.commit()
        ob_bk1_id, ob_bk2_id = ob_bk_1.id, ob_bk_2.id
        s.close()

        holder["principal"] = cli_p
        init_r1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_bk1_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).json()["data"]
        init_r2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_bk2_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).json()["data"]

        cb_r1 = self._post_callback(
            tc, init_r1["checkout_request_id"], init_r1["merchant_request_id"], 2500.0, "RCP-BK2-RACE-A"
        )
        assert cb_r1.status_code == 200, cb_r1.text

        cb_r2 = self._post_callback(
            tc, init_r2["checkout_request_id"], init_r2["merchant_request_id"], 2500.0, "RCP-BK2-RACE-B"
        )
        assert cb_r2.status_code == 409, cb_r2.text

        verify_db = LocalSession()
        try:
            b1_obs = verify_db.scalars(
                select(FinancialObligation).where(
                    FinancialObligation.target_id == uuid.UUID(b1_id),
                    FinancialObligation.target_type.in_(("session", "booking")),
                )
            ).all()
            assert len(b1_obs) == 1

            allocs = verify_db.scalars(
                select(PaymentAllocation).where(PaymentAllocation.obligation_id.in_([ob_bk1_id, ob_bk2_id]))
            ).all()
            assert len(allocs) == 1

            earnings = verify_db.scalars(
                select(ProfessionalEarning).where(
                    ProfessionalEarning.source_type == "session",
                    ProfessionalEarning.source_id == b2_id,
                )
            ).all()
            assert len(earnings) == 1
            assert earnings[0].net_earning == Decimal("2250.00")

            comm_txns = verify_db.scalars(
                select(LedgerTransaction).where(
                    LedgerTransaction.transaction_reference.in_(
                        ["TXN-COMM-RCP-BK2-RACE-A", "TXN-COMM-RCP-BK2-RACE-B"]
                    )
                )
            ).all()
            assert len(comm_txns) == 1

            sess_rows = verify_db.scalars(
                select(SessionModel).where(SessionModel.booking_id == b2_id)
            ).all()
            assert len(sess_rows) == 1

            pay_r2 = verify_db.get(Payment, uuid.UUID(init_r2["payment_id"]))
            assert pay_r2 is not None and pay_r2.status == "pending"
            ob_r2 = verify_db.get(FinancialObligation, ob_bk2_id)
            assert ob_r2 is not None and ob_r2.status == "pending"
            pe_r2 = verify_db.execute(
                select(ProviderEvent).where(ProviderEvent.event_id == init_r2["checkout_request_id"])
            ).scalar_one_or_none()
            assert pe_r2 is None

            # Direct Layer 2 downstream guard: same allocation -> ALREADY_CONFIRMED; distinct allocation -> ConflictError
            integ = PaymentIntegrationService(verify_db)
            idem_res = integ.process_payment_fulfilled(
                PaymentFulfilledEvent(
                    target_id=b2_id,
                    payment_reference="RCP-BK2-RACE-A",
                    amount=Decimal("2500.00"),
                    currency="KES",
                    payment_allocation_id=allocs[0].id,
                    obligation_id=ob_bk1_id,
                )
            )
            assert idem_res.outcome == PaymentFulfillmentOutcome.ALREADY_CONFIRMED

            with pytest.raises(ConflictError):
                integ.process_payment_fulfilled(
                    PaymentFulfilledEvent(
                        target_id=b2_id,
                        payment_reference="RCP-BK2-RACE-B",
                        amount=Decimal("2500.00"),
                        currency="KES",
                        payment_allocation_id=uuid.uuid4(),
                        obligation_id=ob_bk2_id,
                    )
                )
        finally:
            verify_db.close()

    def test_pending_subscription_duplicate_obligation_and_double_callback_blocked(self):
        from psychhub_db.models.payments import SubscriptionEvent

        LocalSession, tc, holder = self._build_per_request_env()
        now = datetime.now(timezone.utc)
        s = LocalSession()
        pro_u = User(
            id=uuid.uuid4(),
            email=f"pro_sub_dup_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="h",
            account_status="active",
        )
        s.add(pro_u)
        s.flush()
        prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_u.id,
            professional_title="Dr. SubDup",
            bio="Bio",
            default_hourly_rate=Decimal("2000.00"),
            currency="KES",
            is_published=False,
        )
        s.add(prof)
        s.flush()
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
        s.add_all([plan, prov])
        s.commit()
        pro_u_id = pro_u.id
        pro_u_email = pro_u.email
        s.close()

        pro_p = AuthenticatedPrincipal(
            id=pro_u_id, email=pro_u_email, roles=["professional"], account_status="active"
        )
        holder["principal"] = pro_p

        chk = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk.status_code == 201, chk.text
        sub_id = uuid.UUID(chk.json()["data"]["subscription"]["id"])
        obl1_id = chk.json()["data"]["obligation_id"]

        # Layer 1: /payments/obligations for pending sub reuses existing obligation
        obl_dup = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": str(sub_id),
                "amount_due": "2000.00",
                "currency": "KES",
                "due_date": (now + timedelta(hours=24)).isoformat(),
            },
        )
        assert obl_dup.status_code == 201, obl_dup.text
        assert obl_dup.json()["data"]["id"] == obl1_id

        # Layer 2: Seed second pending obligation for the pending sub & settle both
        s = LocalSession()
        ob2 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=pro_u_id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=sub_id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=24),
        )
        s.add(ob2)
        s.commit()
        ob2_id = ob2.id
        s.close()

        init1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": obl1_id,
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]
        init2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob2_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]

        cb1 = self._post_callback(
            tc, init1["checkout_request_id"], init1["merchant_request_id"], 2000.0, "RCP-SUB-R4-A"
        )
        assert cb1.status_code == 200, cb1.text

        cb2 = self._post_callback(
            tc, init2["checkout_request_id"], init2["merchant_request_id"], 2000.0, "RCP-SUB-R4-B"
        )
        assert cb2.status_code == 409, cb2.text

        verify_db = LocalSession()
        try:
            sub = verify_db.get(ProfessionalSubscription, sub_id)
            assert sub is not None and sub.status == "active"
            start_dt = (
                sub.current_period_start.replace(tzinfo=timezone.utc)
                if sub.current_period_start.tzinfo is None
                else sub.current_period_start.astimezone(timezone.utc)
            )
            end_dt = (
                sub.current_period_end.replace(tzinfo=timezone.utc)
                if sub.current_period_end.tzinfo is None
                else sub.current_period_end.astimezone(timezone.utc)
            )
            assert (end_dt - start_dt).days == 365
            events = verify_db.scalars(
                select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == sub_id)
            ).all()
            assert [e.event_type for e in events].count("activated") == 1
            assert [e.event_type for e in events].count("renewed") == 0
        finally:
            verify_db.close()


class TestM4Iteration5RemediationRegressions:
    """Regression suite for M4 Iteration 5 findings (prof.id/sub.id unification, revoked checkout, conflict guard, outbox fallback)."""

    @staticmethod
    def _seed_unsubscribed_therapist(LocalSession):
        now = datetime.now(timezone.utc)
        s = LocalSession()
        try:
            pro_u = User(
                id=uuid.uuid4(),
                email=f"pro_m4r5_{uuid.uuid4().hex[:6]}@example.com",
                password_hash="h",
                account_status="active",
            )
            s.add(pro_u)
            s.flush()
            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=pro_u.id,
                professional_title="Dr. M4R5",
                bio="Bio",
                default_hourly_rate=Decimal("2000.00"),
                currency="KES",
                is_published=False,
            )
            s.add(prof)
            s.flush()
            s.add(
                ProfessionalAuthorization(
                    id=uuid.uuid4(),
                    professional_profile_id=prof.id,
                    authorized_by_user_id=pro_u.id,
                    authorization_status="authorized",
                    expires_at=now + timedelta(days=180),
                )
            )
            plan = s.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
            ).scalar_one_or_none()
            if plan is None:
                plan = SubscriptionPlan(
                    id=uuid.uuid4(),
                    plan_code="therapist_annual_kes",
                    name="Annual",
                    billing_interval="annual",
                    price=Decimal("2000.00"),
                    currency="KES",
                    is_active=True,
                )
                s.add(plan)
            prov = s.execute(
                select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
            ).scalar_one_or_none()
            if prov is None:
                prov = PaymentProvider(
                    id=uuid.uuid4(),
                    code="mpesa_c2b",
                    name="M-Pesa",
                    provider_type="mobile_money",
                    is_active=True,
                )
                s.add(prov)
            s.commit()
            pro_p = AuthenticatedPrincipal(
                id=pro_u.id, email=pro_u.email, roles=["professional"], account_status="active"
            )
            return pro_p, prof.id
        finally:
            s.close()

    def test_subscription_prof_id_vs_sub_id_dedup_settlement_guard_and_m5_renewal(self):
        env_builder = TestM4Iteration4DuplicateSettlementRegressions
        now = datetime.now(timezone.utc)
        due = (now + timedelta(hours=24)).isoformat()

        # Part A: checkout(sub.id) -> /payments/obligations(prof.id) reuses same obligation ID
        LocalSession, tc, holder = env_builder._build_per_request_env()
        pro_p1, prof1_id = self._seed_unsubscribed_therapist(LocalSession)
        holder["principal"] = pro_p1

        chk1 = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk1.status_code == 201, chk1.text
        obl_chk1_id = chk1.json()["data"]["obligation_id"]

        obl_prof1 = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": str(prof1_id),
                "amount_due": "2000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_prof1.status_code == 201, obl_prof1.text
        assert obl_prof1.json()["data"]["id"] == obl_chk1_id

        # Part B: /payments/obligations(prof.id) -> checkout reuses same obligation ID
        pro_p2, prof2_id = self._seed_unsubscribed_therapist(LocalSession)
        holder["principal"] = pro_p2

        obl_prof2 = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": str(prof2_id),
                "amount_due": "2000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_prof2.status_code == 201, obl_prof2.text
        obl_prof2_id = obl_prof2.json()["data"]["id"]

        chk2 = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk2.status_code == 201, chk2.text
        assert chk2.json()["data"]["obligation_id"] == obl_prof2_id

        # Part C: Pre-seeded race with prof.id settled first, then sub.id -> 409, cancelled, 365 days;
        # then legitimate post-activation M5 renewal -> 200, 730 days
        pro_p3, prof3_id = self._seed_unsubscribed_therapist(LocalSession)
        holder["principal"] = pro_p3
        chk3 = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk3.status_code == 201, chk3.text
        sub3_id = uuid.UUID(chk3.json()["data"]["subscription"]["id"])
        ob_sub3_id = uuid.UUID(chk3.json()["data"]["obligation_id"])

        s = LocalSession()
        ob_prof3 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=pro_p3.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof3_id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=24),
        )
        s.add(ob_prof3)
        s.commit()
        ob_prof3_id = ob_prof3.id
        s.close()

        init_prof3 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_prof3_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]
        init_sub3 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob_sub3_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]

        cb_prof3 = env_builder._post_callback(
            tc, init_prof3["checkout_request_id"], init_prof3["merchant_request_id"], 2000.0, "RCP-R5-PROF3"
        )
        assert cb_prof3.status_code == 200, cb_prof3.text

        cb_sub3 = env_builder._post_callback(
            tc, init_sub3["checkout_request_id"], init_sub3["merchant_request_id"], 2000.0, "RCP-R5-SUB3"
        )
        assert cb_sub3.status_code == 409, cb_sub3.text

        verify_db = LocalSession()
        try:
            active_subs3 = verify_db.scalars(
                select(ProfessionalSubscription).where(
                    ProfessionalSubscription.professional_profile_id == prof3_id,
                    ProfessionalSubscription.status == "active",
                )
            ).all()
            assert len(active_subs3) == 1
            active_sub3 = active_subs3[0]
            s_dt = active_sub3.current_period_start.replace(tzinfo=timezone.utc) if active_sub3.current_period_start.tzinfo is None else active_sub3.current_period_start.astimezone(timezone.utc)
            e_dt = active_sub3.current_period_end.replace(tzinfo=timezone.utc) if active_sub3.current_period_end.tzinfo is None else active_sub3.current_period_end.astimezone(timezone.utc)
            assert (e_dt - s_dt).days == 365

            stale_ob_sub3 = verify_db.get(FinancialObligation, ob_sub3_id)
            assert stale_ob_sub3 is not None and stale_ob_sub3.status == "cancelled"
        finally:
            verify_db.close()

        # Post-activation M5 renewal: checkout(active_sub.id) + /payments/obligations(prof.id) reuse same renewal obligation and extend to 730 days
        chk_ren = tc.post("/api/v1/finance/subscriptions/checkout", json={"plan_code": "therapist_annual_kes"})
        assert chk_ren.status_code == 201, chk_ren.text
        ren_obl_id = chk_ren.json()["data"]["obligation_id"]

        obl_ren_prof = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": str(prof3_id),
                "amount_due": "2000.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_ren_prof.status_code == 201, obl_ren_prof.text
        assert obl_ren_prof.json()["data"]["id"] == ren_obl_id

        init_ren = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": ren_obl_id,
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]
        cb_ren = env_builder._post_callback(
            tc, init_ren["checkout_request_id"], init_ren["merchant_request_id"], 2000.0, "RCP-R5-REN3"
        )
        assert cb_ren.status_code == 200, cb_ren.text

        verify_db = LocalSession()
        try:
            active_subs3 = verify_db.scalars(
                select(ProfessionalSubscription).where(
                    ProfessionalSubscription.professional_profile_id == prof3_id,
                    ProfessionalSubscription.status == "active",
                )
            ).all()
            assert len(active_subs3) == 1
            s_dt = active_subs3[0].current_period_start.replace(tzinfo=timezone.utc) if active_subs3[0].current_period_start.tzinfo is None else active_subs3[0].current_period_start.astimezone(timezone.utc)
            e_dt = active_subs3[0].current_period_end.replace(tzinfo=timezone.utc) if active_subs3[0].current_period_end.tzinfo is None else active_subs3[0].current_period_end.astimezone(timezone.utc)
            assert (e_dt - s_dt).days == 730
        finally:
            verify_db.close()

        # Part D: Two pre-seeded prof.id pending obligations -> first settles (365d), second cancelled & callback returns 409
        pro_p4, prof4_id = self._seed_unsubscribed_therapist(LocalSession)
        s = LocalSession()
        ob4_a = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=pro_p4.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof4_id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=24),
        )
        ob4_b = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=pro_p4.id,
            obligation_type="subscription_payment",
            target_type="subscription",
            target_id=prof4_id,
            amount_due=Decimal("2000.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=24),
        )
        s.add_all([ob4_a, ob4_b])
        s.commit()
        ob4_a_id, ob4_b_id = ob4_a.id, ob4_b.id
        s.close()

        holder["principal"] = pro_p4
        init4_a = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob4_a_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]
        init4_b = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob4_b_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).json()["data"]

        cb4_a = env_builder._post_callback(
            tc, init4_a["checkout_request_id"], init4_a["merchant_request_id"], 2000.0, "RCP-R5-P4A"
        )
        assert cb4_a.status_code == 200, cb4_a.text

        cb4_b = env_builder._post_callback(
            tc, init4_b["checkout_request_id"], init4_b["merchant_request_id"], 2000.0, "RCP-R5-P4B"
        )
        assert cb4_b.status_code == 409, cb4_b.text

        verify_db = LocalSession()
        try:
            active_subs4 = verify_db.scalars(
                select(ProfessionalSubscription).where(
                    ProfessionalSubscription.professional_profile_id == prof4_id,
                    ProfessionalSubscription.status == "active",
                )
            ).all()
            assert len(active_subs4) == 1
            s_dt = active_subs4[0].current_period_start.replace(tzinfo=timezone.utc) if active_subs4[0].current_period_start.tzinfo is None else active_subs4[0].current_period_start.astimezone(timezone.utc)
            e_dt = active_subs4[0].current_period_end.replace(tzinfo=timezone.utc) if active_subs4[0].current_period_end.tzinfo is None else active_subs4[0].current_period_end.astimezone(timezone.utc)
            assert (e_dt - s_dt).days == 365

            stale_ob4_b = verify_db.get(FinancialObligation, ob4_b_id)
            assert stale_ob4_b is not None and stale_ob4_b.status == "cancelled"
        finally:
            verify_db.close()

    def test_revoked_enrolment_with_prior_paid_obligation_allows_checkout_and_repurchase(self):
        from psychhub_db.models.marketplace import Enrolment, Programme

        env_builder = TestM4Iteration4DuplicateSettlementRegressions
        LocalSession, tc, holder = env_builder._build_per_request_env()
        _, cli_p, prof_id, _ = env_builder._seed_therapist_and_client(LocalSession)
        now = datetime.now(timezone.utc)
        due = (now + timedelta(hours=2)).isoformat()

        s = LocalSession()
        prog1 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_id,
            slug=f"prog-rev-1-{uuid.uuid4().hex[:6]}",
            title="Revoked Checkout Programme 1",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        prog2 = Programme(
            id=uuid.uuid4(),
            creator_profile_id=prof_id,
            slug=f"prog-rev-2-{uuid.uuid4().hex[:6]}",
            title="Revoked Checkout Programme 2",
            summary="Summary",
            description="Description",
            pricing_type="paid",
            price=Decimal("1500.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
            published_at=now,
        )
        s.add_all([prog1, prog2])
        s.commit()
        p1_id, p1_slug, p2_id, p2_slug = prog1.id, prog1.slug, prog2.id, prog2.slug
        s.close()

        holder["principal"] = cli_p

        # 1. Purchase prog1 & prog2 via STK
        for slug, rcp in ((p1_slug, "RCP-REV-INIT-1"), (p2_slug, "RCP-REV-INIT-2")):
            chk = tc.post(f"/api/v1/programmes/{slug}/checkout")
            assert chk.status_code == 201, chk.text
            ob_id = chk.json()["financial_obligation_id"]
            init_r = tc.post(
                "/api/v1/payments/initiate",
                json={
                    "obligation_id": ob_id,
                    "provider_code": "mpesa_c2b",
                    "phone_number": "0712345678",
                    "amount": "1500.00",
                    "currency": "KES",
                },
            ).json()["data"]
            cb_r = env_builder._post_callback(
                tc, init_r["checkout_request_id"], init_r["merchant_request_id"], 1500.0, rcp
            )
            assert cb_r.status_code == 200, cb_r.text

        # Simulate enrolment revocation while prior FinancialObligation remains 'paid'
        s = LocalSession()
        for pid in (p1_id, p2_id):
            enr = s.execute(
                select(Enrolment).where(Enrolment.user_id == cli_p.id, Enrolment.programme_id == pid)
            ).scalar_one()
            enr.status = "revoked"
        s.commit()
        s.close()

        # Path A (prog1): /checkout directly when Enrolment.status == 'revoked' & prior 'paid' ob exists -> 201 -> STK -> 200
        chk_rep1 = tc.post(f"/api/v1/programmes/{p1_slug}/checkout")
        assert chk_rep1.status_code == 201, chk_rep1.text
        ob_rep1_id = chk_rep1.json()["financial_obligation_id"]
        init_rep1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": ob_rep1_id,
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "1500.00",
                "currency": "KES",
            },
        ).json()["data"]
        cb_rep1 = env_builder._post_callback(
            tc, init_rep1["checkout_request_id"], init_rep1["merchant_request_id"], 1500.0, "RCP-REV-REP-1"
        )
        assert cb_rep1.status_code == 200, cb_rep1.text

        # Path B (prog2): /payments/obligations first -> /checkout (transitions to pending_payment) -> STK -> 200
        obl_rep2 = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": str(p2_id),
                "amount_due": "1500.00",
                "currency": "KES",
                "due_date": due,
            },
        )
        assert obl_rep2.status_code == 201, obl_rep2.text
        ob_rep2_id = obl_rep2.json()["data"]["id"]

        chk_rep2 = tc.post(f"/api/v1/programmes/{p2_slug}/checkout")
        assert chk_rep2.status_code == 201, chk_rep2.text
        assert chk_rep2.json()["financial_obligation_id"] == ob_rep2_id

        init_rep2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": ob_rep2_id,
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "1500.00",
                "currency": "KES",
            },
        ).json()["data"]
        cb_rep2 = env_builder._post_callback(
            tc, init_rep2["checkout_request_id"], init_rep2["merchant_request_id"], 1500.0, "RCP-REV-REP-2"
        )
        assert cb_rep2.status_code == 200, cb_rep2.text

        verify_db = LocalSession()
        try:
            for pid in (p1_id, p2_id):
                enr = verify_db.execute(
                    select(Enrolment).where(Enrolment.user_id == cli_p.id, Enrolment.programme_id == pid)
                ).scalar_one()
                assert enr.status == "active"
        finally:
            verify_db.close()

    def test_payment_conflict_unallocated_after_refund_blocks_preseeded_second_obligation(self):
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.finance import LedgerTransaction
        from psychhub_db.models.payments import ProfessionalEarning, ProviderEvent

        env_builder = TestM4Iteration4DuplicateSettlementRegressions
        LocalSession, tc, holder = env_builder._build_per_request_env()
        _, cli_p, prof_id, svc_id = env_builder._seed_therapist_and_client(
            LocalSession, service_price=Decimal("2500.00")
        )
        now = datetime.now(timezone.utc)
        slot_start = (now + timedelta(days=3)).replace(hour=11, minute=0, second=0, microsecond=0)

        holder["principal"] = cli_p
        res_resp = tc.post(
            "/api/v1/bookings/reserve",
            json={
                "professional_profile_id": str(prof_id),
                "service_id": str(svc_id),
                "start_time": slot_start.isoformat(),
            },
        )
        assert res_resp.status_code == 201, res_resp.text
        booking_id = uuid.UUID(res_resp.json()["data"]["booking_id"])

        obl1 = tc.post(
            "/api/v1/payments/obligations",
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": str(booking_id),
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": (now + timedelta(hours=2)).isoformat(),
            },
        )
        assert obl1.status_code == 201, obl1.text
        ob1_id = uuid.UUID(obl1.json()["data"]["id"])

        # Expire client's hold, create competing confirmed reservation on same slot, and pre-seed second pending obligation
        s = LocalSession()
        fin_u = User(
            id=uuid.uuid4(),
            email=f"fin_conf_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="h",
            account_status="active",
        )
        comp_u = User(
            id=uuid.uuid4(),
            email=f"comp_conf_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="h",
            account_status="active",
        )
        s.add_all([fin_u, comp_u])
        s.flush()

        booking = s.get(Booking, booking_id)
        orig_res = s.get(SlotReservation, booking.slot_reservation_id)
        orig_res.expires_at = now - timedelta(minutes=5)
        orig_res.status = "expired"

        comp_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof_id,
            client_user_id=comp_u.id,
            service_id=svc_id,
            start_time=orig_res.start_time,
            end_time=orig_res.end_time,
            expires_at=orig_res.end_time,
            status="confirmed",
        )
        ob2 = FinancialObligation(
            id=uuid.uuid4(),
            debtor_user_id=cli_p.id,
            obligation_type="session_payment",
            target_type="session",
            target_id=booking_id,
            amount_due=Decimal("2500.00"),
            amount_paid=Decimal("0.00"),
            currency="KES",
            status="pending",
            due_date=now + timedelta(hours=2),
        )
        s.add_all([comp_res, ob2])
        s.commit()
        fin_p = AuthenticatedPrincipal(
            id=fin_u.id, email=fin_u.email, roles=["finance_manager"], account_status="active"
        )
        ob2_id = ob2.id
        s.close()

        init1 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob1_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).json()["data"]
        init2 = tc.post(
            "/api/v1/payments/initiate",
            json={
                "obligation_id": str(ob2_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).json()["data"]

        # First callback triggers Case B -> payment_conflict_unallocated
        cb1 = env_builder._post_callback(
            tc, init1["checkout_request_id"], init1["merchant_request_id"], 2500.0, "RCP-CONF-1"
        )
        assert cb1.status_code == 200, cb1.text

        s = LocalSession()
        try:
            b_after_cb1 = s.get(Booking, booking_id)
            assert b_after_cb1 is not None and b_after_cb1.status == "payment_conflict_unallocated"
            alloc1 = s.execute(
                select(PaymentAllocation).where(PaymentAllocation.obligation_id == ob1_id)
            ).scalar_one()
            alloc1_id = alloc1.id
        finally:
            s.close()

        # Full refund of first obligation
        holder["principal"] = fin_p
        ref_resp = tc.post(
            "/api/v1/payments/refunds",
            json={
                "payment_id": init1["payment_id"],
                "payment_allocation_id": str(alloc1_id),
                "amount": "2500.00",
                "currency": "KES",
                "refund_type": "full",
                "reason": "Slot lost to competing reservation",
            },
        )
        assert ref_resp.status_code == 200, ref_resp.text

        # Second pre-seeded pending obligation callback MUST be rejected with 409!
        cb2 = env_builder._post_callback(
            tc, init2["checkout_request_id"], init2["merchant_request_id"], 2500.0, "RCP-CONF-2"
        )
        assert cb2.status_code == 409, cb2.text

        verify_db = LocalSession()
        try:
            earnings = verify_db.scalars(
                select(ProfessionalEarning).where(
                    ProfessionalEarning.source_type == "session",
                    ProfessionalEarning.source_id == booking_id,
                )
            ).all()
            assert len(earnings) == 1
            assert earnings[0].status == "reversed"

            comm_txns = verify_db.scalars(
                select(LedgerTransaction).where(
                    LedgerTransaction.transaction_reference.in_(
                        ["TXN-COMM-RCP-CONF-1", "TXN-COMM-RCP-CONF-2"]
                    )
                )
            ).all()
            assert len(comm_txns) == 1

            pe2 = verify_db.execute(
                select(ProviderEvent).where(ProviderEvent.event_id == init2["checkout_request_id"])
            ).scalar_one_or_none()
            assert pe2 is None
        finally:
            verify_db.close()

    def test_outbox_only_confirmed_booking_rejects_distinct_ids_and_reference(self, db: Session, therapist):
        from backend.app.core.exceptions import ConflictError
        from backend.app.modules.bookings.payment_integration import (
            PaymentFulfilledEvent,
            PaymentFulfillmentOutcome,
            PaymentIntegrationService,
        )
        from psychhub_db.models.bookings import Booking, SlotReservation
        from psychhub_db.models.professionals import ProfessionalService

        pro_p, prof = therapist
        TestM4BatchCRemediationRegressions._activate_therapist_via_stk(db, pro_p, "RCP-OUTBOX-SUB")

        client_u = User(
            id=uuid.uuid4(),
            email=f"cli_outbox_{uuid.uuid4().hex[:6]}@example.com",
            password_hash="h",
            account_status="active",
        )
        db.add(client_u)
        db.flush()

        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Outbox Test Session",
            description="60m",
            service_type="individual_therapy",
            duration_minutes=60,
            price=Decimal("2500.00"),
            currency="KES",
            is_active=True,
        )
        db.add(svc)
        db.flush()

        now = datetime.now(timezone.utc)
        res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=client_u.id,
            service_id=svc.id,
            start_time=now + timedelta(days=4),
            end_time=now + timedelta(days=4, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db.add(res)
        db.flush()

        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-OBX-{uuid.uuid4().hex[:6].upper()}",
            client_user_id=client_u.id,
            professional_profile_id=prof.id,
            service_id=svc.id,
            slot_reservation_id=res.id,
            start_time=res.start_time,
            end_time=res.end_time,
            price_snapshot=Decimal("2500.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="pending_payment",
        )
        db.add(booking)
        db.commit()

        integ = PaymentIntegrationService(db)
        first = integ.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=booking.id,
                payment_reference="REF-DIRECT-ONE",
                amount=Decimal("2500.00"),
                currency="KES",
            )
        )
        assert first.outcome == PaymentFulfillmentOutcome.CONFIRMED_NORMAL
        db.commit()

        # Same reference with IDs -> ALREADY_CONFIRMED
        replay = integ.process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=booking.id,
                payment_reference="REF-DIRECT-ONE",
                amount=Decimal("2500.00"),
                currency="KES",
                payment_allocation_id=uuid.uuid4(),
                obligation_id=uuid.uuid4(),
            )
        )
        assert replay.outcome == PaymentFulfillmentOutcome.ALREADY_CONFIRMED

        # Distinct reference even when payment_allocation_id / obligation_id are provided -> ConflictError
        with pytest.raises(ConflictError):
            integ.process_payment_fulfilled(
                PaymentFulfilledEvent(
                    target_id=booking.id,
                    payment_reference="REF-DIRECT-TWO",
                    amount=Decimal("2500.00"),
                    currency="KES",
                    payment_allocation_id=uuid.uuid4(),
                    obligation_id=uuid.uuid4(),
                )
            )
