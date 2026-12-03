"""Wave 2 PostgreSQL Live Triggers, Partial Unique Indexes & E2E Flow Verification.

Runs directly against PostgreSQL (`PSYCHHUB_TEST_DATABASE_URL`, e.g. `psychhub_test`)
using the `db_session` fixture from `backend/tests/conftest.py`.
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.modules.finance.schemas import (
    PayoutBatchCreateRequest,
    ReconciliationRunRequest,
    SubscriptionCheckoutRequest,
)
from backend.app.modules.finance.service import FinanceService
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
from psychhub_db.models.bookings import Booking, SlotReservation
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
)
from psychhub_db.models.identity import User
from psychhub_db.models.payments import (
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


def _cb(checkout_id: str, amount: float, receipt: str) -> MpesaCallbackPayload:
    return MpesaCallbackPayload(
        Body=MpesaStkCallbackBody(
            stkCallback=MpesaStkCallback(
                MerchantRequestID=f"MR-{uuid.uuid4().hex[:6]}",
                CheckoutRequestID=checkout_id,
                ResultCode=0,
                ResultDesc="Success",
                CallbackMetadata=MpesaCallbackMetadata(
                    Item=[
                        MpesaCallbackMetadataItem(Name="Amount", Value=amount),
                        MpesaCallbackMetadataItem(Name="MpesaReceiptNumber", Value=receipt),
                    ]
                ),
            )
        )
    )


class TestPostgreSQLLiveTriggersAndConstraints:
    """Executes real PostgreSQL trigger & constraint assertions against psychhub_test."""

    def test_postgres_trigger_blocks_unbalanced_and_mutation_while_allowing_payment_flows(
        self, db_session: Session
    ):
        if db_session.bind.dialect.name != "postgresql":
            pytest.skip("PostgreSQL trigger test requires PostgreSQL dialect")

        now = datetime.now(timezone.utc)
        suffix = uuid.uuid4().hex[:8]
        pro_user = User(
            id=uuid.uuid4(),
            email=f"pg_pro_{suffix}@psychhub.ke",
            password_hash="hash",
            account_status="active",
            email_verified=True,
        )
        client_user = User(
            id=uuid.uuid4(),
            email=f"pg_client_{suffix}@psychhub.ke",
            password_hash="hash",
            account_status="active",
            email_verified=True,
        )
        maker_user = User(
            id=uuid.uuid4(),
            email=f"pg_maker_{suffix}@psychhub.ke",
            password_hash="hash",
            account_status="active",
            email_verified=True,
        )
        checker_user = User(
            id=uuid.uuid4(),
            email=f"pg_checker_{suffix}@psychhub.ke",
            password_hash="hash",
            account_status="active",
            email_verified=True,
        )
        db_session.add_all([pro_user, client_user, maker_user, checker_user])
        db_session.flush()

        prof = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_user.id,
            professional_title="Psychiatrist",
            bio="PG Trigger Test",
            default_hourly_rate=Decimal("3000.00"),
            currency="KES",
            is_published=True,
        )
        db_session.add(prof)
        db_session.flush()
        db_session.add(
            ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorization_status="authorized",
                authorized_by_user_id=checker_user.id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
        )
        db_session.commit()

        pro_p = AuthenticatedPrincipal(id=pro_user.id, email=pro_user.email, roles=["professional"])
        client_p = AuthenticatedPrincipal(id=client_user.id, email=client_user.email, roles=["client"])
        maker_p = AuthenticatedPrincipal(id=maker_user.id, email=maker_user.email, roles=["finance_manager"])
        checker_p = AuthenticatedPrincipal(id=checker_user.id, email=checker_user.email, roles=["finance_manager"])

        fin = FinanceService()
        pay = PaymentService()

        # 1. End-to-end subscription checkout -> M-Pesa callback triggers GL posting under PG triggers!
        co = fin.initiate_subscription_checkout(db_session, pro_p, SubscriptionCheckoutRequest())
        init_sub = pay.initiate_payment(
            db_session,
            pro_p,
            PaymentInitiateRequest(
                obligation_id=co["obligation"].id,
                provider_code="mpesa_c2b",
                phone_number="0712345678",
                amount=Decimal("2000.00"),
                currency="KES",
            ),
        )
        cb_sub = _cb(init_sub["checkout_request_id"], 2000.0, f"PG-SUB-{suffix}")
        res_sub = pay.process_mpesa_callback(db_session, cb_sub, raw_body=cb_sub.model_dump_json())
        assert res_sub["status"] == "completed"

        active_sub = fin.get_current_subscription(db_session, pro_p)
        assert active_sub is not None and active_sub.status == "active"

        # 2. Verify partial unique index `uq_prof_sub_one_active` blocks second active row
        plan = db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        dup_sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="active",
            current_period_start=now,
            current_period_end=now + timedelta(days=365),
        )
        db_session.add(dup_sub)
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()

        # Historical expired row for same profile succeeds cleanly
        exp_sub = ProfessionalSubscription(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            plan_id=plan.id,
            status="expired",
            current_period_start=now - timedelta(days=730),
            current_period_end=now - timedelta(days=365),
        )
        db_session.add(exp_sub)
        db_session.commit()

        # 3. Verify booking payment -> earnings -> payout Maker != Checker -> settlement under PG triggers
        svc = ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            title="Clinical Session",
            description="PG session",
            service_type="individual_therapy",
            duration_minutes=50,
            price=Decimal("3000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(svc)
        db_session.flush()
        slot_res = SlotReservation(
            id=uuid.uuid4(),
            professional_profile_id=prof.id,
            client_user_id=client_user.id,
            service_id=svc.id,
            start_time=now + timedelta(days=2),
            end_time=now + timedelta(days=2, hours=1),
            expires_at=now + timedelta(minutes=15),
            status="reserved",
        )
        db_session.add(slot_res)
        db_session.flush()
        booking = Booking(
            id=uuid.uuid4(),
            booking_reference=f"BK-PG-{suffix.upper()}",
            client_user_id=client_user.id,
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
        db_session.add(booking)
        db_session.commit()

        ob = pay.create_obligation(
            db_session,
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
        init_bk = pay.initiate_payment(
            db_session,
            client_p,
            PaymentInitiateRequest(
                obligation_id=ob.id,
                provider_code="mpesa_c2b",
                phone_number="0722334455",
                amount=Decimal("3000.00"),
                currency="KES",
            ),
        )
        cb_bk = _cb(init_bk["checkout_request_id"], 3000.0, f"PG-BK-{suffix}")
        res_bk = pay.process_mpesa_callback(db_session, cb_bk, raw_body=cb_bk.model_dump_json())
        assert res_bk["status"] == "completed"
        db_session.refresh(booking)
        assert booking.status == "confirmed"

        payout = fin.create_payout_batch(
            db_session, maker_p, PayoutBatchCreateRequest(professional_profile_id=prof.id)
        )
        fin.approve_payout_batch(db_session, checker_p, payout.id)
        settled = fin.confirm_payout_settlement(
            db_session, checker_p, payout.id, f"PG-B2C-{suffix}"
        )
        assert settled.status == "completed"

        # 4. Verify PG check constraint `ck_payout_maker_checker_distinct` rejects same maker & approver at SQL level
        bad_payout = Payout(
            id=uuid.uuid4(),
            payout_reference=f"PO-BAD-{suffix.upper()}",
            professional_profile_id=prof.id,
            total_amount=Decimal("100.00"),
            currency="KES",
            payout_provider="mpesa_b2c",
            status="processing",
            created_by_user_id=maker_user.id,
            approved_by_user_id=maker_user.id,
        )
        db_session.add(bad_payout)
        with pytest.raises(IntegrityError):
            db_session.flush()
        db_session.rollback()

        # 5. Verify PG trigger `trg_ledger_transaction_balance` rejects unbalanced posted transaction
        acc_1000 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1000")).scalar_one()
        unbalanced = LedgerTransaction(
            id=uuid.uuid4(),
            transaction_reference=f"TXN-UNBAL-{suffix}",
            transaction_type="adjustment",
            source_document_type="test",
            source_document_id=uuid.uuid4(),
            is_posted=False,
            created_at=now,
        )
        db_session.add(unbalanced)
        db_session.flush()
        db_session.add(
            LedgerEntry(
                id=uuid.uuid4(),
                transaction_id=unbalanced.id,
                account_id=acc_1000.id,
                entry_type="debit",
                amount=Decimal("100.00"),
                currency="KES",
                sequence_order=1,
            )
        )
        db_session.flush()
        unbalanced.is_posted = True
        with pytest.raises(DBAPIError):
            db_session.flush()
        db_session.rollback()

        # 6. Verify PG trigger `trg_posted_ledger_immutability` blocks UPDATE/DELETE on posted entries
        posted_entry = db_session.execute(
            select(LedgerEntry)
            .join(LedgerTransaction, LedgerTransaction.id == LedgerEntry.transaction_id)
            .where(LedgerTransaction.is_posted == True)  # noqa: E712
        ).scalars().first()
        assert posted_entry is not None
        with pytest.raises(DBAPIError):
            db_session.execute(
                text("UPDATE ledger_entries SET amount = 99999.00 WHERE id = :id"),
                {"id": str(posted_entry.id)},
            )
        db_session.rollback()

    def test_concurrent_create_refund_vs_cancel_subscription_no_deadlock_postgresql(
        self, test_engine
    ):
        """Verify canonical lock ordering prevents PostgreSQL DeadlockDetected under concurrent create_refund vs cancel_subscription."""
        if test_engine.dialect.name != "postgresql":
            pytest.skip("PostgreSQL concurrency test requires PostgreSQL dialect")

        from sqlalchemy import delete
        from backend.app.core.exceptions import ConflictError, NotFoundError
        from backend.app.modules.finance.schemas import SubscriptionCancelRequest
        from backend.app.modules.payments.schemas import RefundCreateRequest
        from psychhub_db.models.payments import (
            FinancialObligation,
            Payment,
            PaymentAllocation,
            PaymentProvider,
        )

        suffix = uuid.uuid4().hex[:8]
        now = datetime.now(timezone.utc)
        setup_sess = Session(bind=test_engine)
        pro_user_id = None
        fin_user_id = None
        prof_id = None
        auth_id = None
        sub_id = None
        ob_id = None
        pay_id = None
        alloc_id = None
        try:
            pro_user = User(
                id=uuid.uuid4(),
                email=f"pg_conc_pro_{suffix}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            fin_user = User(
                id=uuid.uuid4(),
                email=f"pg_conc_fin_{suffix}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            setup_sess.add_all([pro_user, fin_user])
            setup_sess.flush()
            pro_user_id = pro_user.id
            fin_user_id = fin_user.id

            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=pro_user.id,
                professional_title="Psychologist",
                bio="PG Concurrency Test",
                default_hourly_rate=Decimal("2000.00"),
                currency="KES",
                is_published=True,
            )
            setup_sess.add(prof)
            setup_sess.flush()
            prof_id = prof.id

            auth = ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorization_status="authorized",
                authorized_by_user_id=fin_user.id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
            setup_sess.add(auth)
            setup_sess.flush()
            auth_id = auth.id

            plan = setup_sess.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
            ).scalar_one_or_none()
            if plan is None:
                plan = SubscriptionPlan(
                    id=uuid.uuid4(),
                    plan_code="therapist_annual_kes",
                    name="Annual Therapist Subscription",
                    billing_interval="annual",
                    price=Decimal("2000.00"),
                    currency="KES",
                    is_active=True,
                )
                setup_sess.add(plan)
                setup_sess.flush()

            provider = setup_sess.execute(
                select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
            ).scalar_one_or_none()
            if provider is None:
                provider = PaymentProvider(
                    id=uuid.uuid4(),
                    code="mpesa_c2b",
                    name="Safaricom M-Pesa",
                    provider_type="mobile_money",
                    is_active=True,
                )
                setup_sess.add(provider)
                setup_sess.flush()

            sub_id = uuid.uuid4()
            ob = FinancialObligation(
                id=uuid.uuid4(),
                debtor_user_id=pro_user.id,
                obligation_type="subscription_payment",
                target_type="subscription",
                target_id=sub_id,
                amount_due=Decimal("2000.00"),
                amount_paid=Decimal("2000.00"),
                currency="KES",
                status="paid",
                due_date=now + timedelta(hours=1),
            )
            setup_sess.add(ob)
            setup_sess.flush()
            ob_id = ob.id

            pay_row = Payment(
                id=uuid.uuid4(),
                payment_reference=f"PAY-CONC-{suffix}",
                provider_id=provider.id,
                payer_user_id=pro_user.id,
                obligation_id=ob.id,
                provider_receipt_number=f"RCP-CONC-{suffix}",
                amount=Decimal("2000.00"),
                currency="KES",
                payment_purpose="subscription_payment",
                status="completed",
            )
            setup_sess.add(pay_row)
            setup_sess.flush()
            pay_id = pay_row.id

            alloc = PaymentAllocation(
                id=uuid.uuid4(),
                payment_id=pay_row.id,
                obligation_id=ob.id,
                allocated_amount=Decimal("2000.00"),
                currency="KES",
            )
            setup_sess.add(alloc)
            setup_sess.flush()
            alloc_id = alloc.id

            sub = ProfessionalSubscription(
                id=sub_id,
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
                cancel_at_period_end=False,
                payment_allocation_id=alloc.id,
            )
            setup_sess.add(sub)
            setup_sess.commit()

            pro_p = AuthenticatedPrincipal(
                id=pro_user.id, email=pro_user.email, roles=["professional"]
            )
            fin_p = AuthenticatedPrincipal(
                id=fin_user.id, email=fin_user.email, roles=["finance_manager"]
            )

            barrier = threading.Barrier(2)
            errors: list[BaseException] = []
            outcomes: dict[str, str] = {}

            def _cancel_worker():
                s1 = Session(bind=test_engine)
                s1.commit = s1.flush  # keep real PG FOR UPDATE locks until rollback without leaving rows
                try:
                    barrier.wait(timeout=5)
                    res_sub = FinanceService().cancel_subscription(
                        s1,
                        pro_p,
                        SubscriptionCancelRequest(immediate=False, reason="Concurrent cancel"),
                    )
                    assert res_sub.cancel_at_period_end is True
                    outcomes["cancel"] = "ok"
                except (ConflictError, NotFoundError):
                    outcomes["cancel"] = "conflict"
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    s1.rollback()
                    s1.close()

            def _refund_worker():
                s2 = Session(bind=test_engine)
                s2.commit = s2.flush  # keep real PG FOR UPDATE locks & trigger checks until rollback
                try:
                    barrier.wait(timeout=5)
                    ref = PaymentService().create_refund(
                        s2,
                        fin_p,
                        RefundCreateRequest(
                            payment_id=pay_id,
                            payment_allocation_id=alloc_id,
                            amount=Decimal("500.00"),
                            currency="KES",
                            refund_type="partial",
                            reason="Concurrent partial sub refund",
                        ),
                    )
                    assert ref.status == "completed"
                    sub_row = s2.get(ProfessionalSubscription, sub_id)
                    assert sub_row is not None and sub_row.status == "cancelled"
                    outcomes["refund"] = "ok"
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    s2.rollback()
                    s2.close()

            t1 = threading.Thread(target=_cancel_worker)
            t2 = threading.Thread(target=_refund_worker)
            t1.start()
            t2.start()
            t1.join(timeout=15)
            t2.join(timeout=15)

            assert not errors, f"Concurrent execution raised error(s): {errors!r}"
            assert outcomes.get("refund") == "ok"
            assert outcomes.get("cancel") in ("ok", "conflict")
        finally:
            setup_sess.close()
            clean_sess = Session(bind=test_engine)
            try:
                if sub_id:
                    clean_sess.execute(
                        delete(ProfessionalSubscription).where(ProfessionalSubscription.id == sub_id)
                    )
                if alloc_id:
                    clean_sess.execute(
                        delete(PaymentAllocation).where(PaymentAllocation.id == alloc_id)
                    )
                if pay_id:
                    clean_sess.execute(delete(Payment).where(Payment.id == pay_id))
                if ob_id:
                    clean_sess.execute(
                        delete(FinancialObligation).where(FinancialObligation.id == ob_id)
                    )
                if auth_id:
                    clean_sess.execute(
                        delete(ProfessionalAuthorization).where(ProfessionalAuthorization.id == auth_id)
                    )
                if prof_id:
                    clean_sess.execute(
                        delete(ProfessionalProfile).where(ProfessionalProfile.id == prof_id)
                    )
                user_ids = [u for u in (pro_user_id, fin_user_id) if u is not None]
                if user_ids:
                    clean_sess.execute(delete(User).where(User.id.in_(user_ids)))
                clean_sess.commit()
            finally:
                clean_sess.close()

    def test_concurrent_create_refund_vs_mpesa_callback_booking_no_deadlock_postgresql(
        self, test_engine
    ):
        """Verify canonical lock ordering prevents PostgreSQL DeadlockDetected under concurrent create_refund vs process_mpesa_callback on Booking."""
        if test_engine.dialect.name != "postgresql":
            pytest.skip("PostgreSQL concurrency test requires PostgreSQL dialect")

        from sqlalchemy import delete
        from backend.app.core.exceptions import ConflictError
        from backend.app.modules.payments.schemas import RefundCreateRequest
        from psychhub_db.models.bookings import SessionModel
        from psychhub_db.models.payments import (
            FinancialObligation,
            Payment,
            PaymentAllocation,
            PaymentProvider,
        )

        suffix = uuid.uuid4().hex[:8]
        now = datetime.now(timezone.utc)
        setup_sess = Session(bind=test_engine)
        pro_user_id = None
        client_user_id = None
        fin_user_id = None
        prof_id = None
        auth_id = None
        sub_id = None
        svc_id = None
        slot_id = None
        booking_id = None
        session_id = None
        ob_id = None
        pay_settled_id = None
        pay_pending_id = None
        alloc_id = None
        try:
            pro_user = User(
                id=uuid.uuid4(),
                email=f"pg_bk_pro_{suffix}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            client_user = User(
                id=uuid.uuid4(),
                email=f"pg_bk_cli_{suffix}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            fin_user = User(
                id=uuid.uuid4(),
                email=f"pg_bk_fin_{suffix}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            setup_sess.add_all([pro_user, client_user, fin_user])
            setup_sess.flush()
            pro_user_id = pro_user.id
            client_user_id = client_user.id
            fin_user_id = fin_user.id

            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=pro_user.id,
                professional_title="Psychologist",
                bio="PG Booking Concurrency Test",
                default_hourly_rate=Decimal("3000.00"),
                currency="KES",
                is_published=True,
            )
            setup_sess.add(prof)
            setup_sess.flush()
            prof_id = prof.id

            auth = ProfessionalAuthorization(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                authorization_status="authorized",
                authorized_by_user_id=fin_user.id,
                authorized_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=365),
            )
            setup_sess.add(auth)
            setup_sess.flush()
            auth_id = auth.id

            plan = setup_sess.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
            ).scalar_one_or_none()
            if plan is None:
                plan = SubscriptionPlan(
                    id=uuid.uuid4(),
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
            )
            setup_sess.add(sub)
            setup_sess.flush()
            sub_id = sub.id

            svc = ProfessionalService(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                title="PG Concurrency Session",
                description="Session",
                service_type="individual_therapy",
                duration_minutes=50,
                price=Decimal("3000.00"),
                currency="KES",
                is_active=True,
            )
            setup_sess.add(svc)
            setup_sess.flush()
            svc_id = svc.id

            slot_res = SlotReservation(
                id=uuid.uuid4(),
                professional_profile_id=prof.id,
                client_user_id=client_user.id,
                service_id=svc.id,
                start_time=now + timedelta(days=3),
                end_time=now + timedelta(days=3, hours=1),
                expires_at=now + timedelta(minutes=15),
                status="confirmed",
            )
            setup_sess.add(slot_res)
            setup_sess.flush()
            slot_id = slot_res.id

            booking = Booking(
                id=uuid.uuid4(),
                booking_reference=f"BK-PGC-{suffix.upper()}",
                client_user_id=client_user.id,
                professional_profile_id=prof.id,
                service_id=svc.id,
                slot_reservation_id=slot_res.id,
                start_time=slot_res.start_time,
                end_time=slot_res.end_time,
                price_snapshot=Decimal("3000.00"),
                currency_snapshot="KES",
                booking_type="direct_booking",
                status="confirmed",
            )
            setup_sess.add(booking)
            setup_sess.flush()
            booking_id = booking.id

            sess_row = SessionModel(
                id=uuid.uuid4(),
                booking_id=booking.id,
                professional_user_id=pro_user.id,
                client_user_id=client_user.id,
                session_status="scheduled",
            )
            setup_sess.add(sess_row)
            setup_sess.flush()
            session_id = sess_row.id

            provider = setup_sess.execute(
                select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
            ).scalar_one_or_none()
            if provider is None:
                provider = PaymentProvider(
                    id=uuid.uuid4(),
                    code="mpesa_c2b",
                    name="Safaricom M-Pesa",
                    provider_type="mobile_money",
                    is_active=True,
                )
                setup_sess.add(provider)
                setup_sess.flush()

            ob = FinancialObligation(
                id=uuid.uuid4(),
                debtor_user_id=client_user.id,
                obligation_type="session_payment",
                target_type="session",
                target_id=booking.id,
                amount_due=Decimal("3000.00"),
                amount_paid=Decimal("3000.00"),
                currency="KES",
                status="paid",
                due_date=now + timedelta(hours=1),
            )
            setup_sess.add(ob)
            setup_sess.flush()
            ob_id = ob.id

            pay_settled = Payment(
                id=uuid.uuid4(),
                payment_reference=f"PAY-PGC1-{suffix}",
                provider_id=provider.id,
                payer_user_id=client_user.id,
                obligation_id=ob.id,
                provider_receipt_number=f"RCP-PGC1-{suffix}",
                amount=Decimal("3000.00"),
                currency="KES",
                payment_purpose="session_payment",
                status="completed",
            )
            checkout_pending = f"ws_CO_PGC_{suffix}"
            pay_pending = Payment(
                id=uuid.uuid4(),
                payment_reference=f"PAY-PGC2-{suffix}",
                provider_id=provider.id,
                payer_user_id=client_user.id,
                obligation_id=ob.id,
                merchant_request_id=f"MR-PGC-{suffix}",
                checkout_request_id=checkout_pending,
                amount=Decimal("3000.00"),
                currency="KES",
                payment_purpose="session_payment",
                status="pending",
            )
            setup_sess.add_all([pay_settled, pay_pending])
            setup_sess.flush()
            pay_settled_id = pay_settled.id
            pay_pending_id = pay_pending.id

            alloc = PaymentAllocation(
                id=uuid.uuid4(),
                payment_id=pay_settled.id,
                obligation_id=ob.id,
                allocated_amount=Decimal("3000.00"),
                currency="KES",
            )
            setup_sess.add(alloc)
            setup_sess.flush()
            alloc_id = alloc.id
            setup_sess.commit()

            fin_p = AuthenticatedPrincipal(
                id=fin_user.id, email=fin_user.email, roles=["finance_manager"]
            )
            cb_payload = _cb(checkout_pending, 3000.0, f"RCP-PGC2-{suffix}")
            raw_cb = cb_payload.model_dump_json()

            barrier = threading.Barrier(2)
            errors: list[BaseException] = []
            outcomes: dict[str, str] = {}

            def _callback_worker():
                s1 = Session(bind=test_engine)
                s1.commit = s1.flush  # real PG FOR UPDATE locks & trigger checks until rollback
                try:
                    barrier.wait(timeout=5)
                    PaymentService().process_mpesa_callback(s1, cb_payload, raw_body=raw_cb)
                    outcomes["callback"] = "ok"
                except ConflictError:
                    outcomes["callback"] = "conflict"
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    s1.rollback()
                    s1.close()

            def _refund_worker():
                s2 = Session(bind=test_engine)
                s2.commit = s2.flush  # real PG FOR UPDATE locks & trigger checks until rollback
                try:
                    barrier.wait(timeout=5)
                    ref = PaymentService().create_refund(
                        s2,
                        fin_p,
                        RefundCreateRequest(
                            payment_id=pay_settled_id,
                            payment_allocation_id=alloc_id,
                            amount=Decimal("500.00"),
                            currency="KES",
                            refund_type="partial",
                            reason="Concurrent booking partial refund",
                        ),
                    )
                    assert ref.status == "completed"
                    bk_row = s2.get(Booking, booking_id)
                    ob_row = s2.get(FinancialObligation, ob_id)
                    assert bk_row is not None and bk_row.status == "cancelled"
                    assert ob_row is not None and ob_row.status == "cancelled"
                    outcomes["refund"] = "ok"
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    s2.rollback()
                    s2.close()

            t1 = threading.Thread(target=_callback_worker)
            t2 = threading.Thread(target=_refund_worker)
            t1.start()
            t2.start()
            t1.join(timeout=15)
            t2.join(timeout=15)

            assert not errors, f"Concurrent booking refund vs callback raised error(s): {errors!r}"
            assert outcomes.get("refund") == "ok"
            assert outcomes.get("callback") == "conflict"
        finally:
            setup_sess.close()
            clean_sess = Session(bind=test_engine)
            try:
                if session_id:
                    clean_sess.execute(delete(SessionModel).where(SessionModel.id == session_id))
                if alloc_id:
                    clean_sess.execute(delete(PaymentAllocation).where(PaymentAllocation.id == alloc_id))
                for pid in (pay_pending_id, pay_settled_id):
                    if pid:
                        clean_sess.execute(delete(Payment).where(Payment.id == pid))
                if ob_id:
                    clean_sess.execute(delete(FinancialObligation).where(FinancialObligation.id == ob_id))
                if booking_id:
                    clean_sess.execute(delete(Booking).where(Booking.id == booking_id))
                if slot_id:
                    clean_sess.execute(delete(SlotReservation).where(SlotReservation.id == slot_id))
                if svc_id:
                    clean_sess.execute(delete(ProfessionalService).where(ProfessionalService.id == svc_id))
                if sub_id:
                    clean_sess.execute(delete(ProfessionalSubscription).where(ProfessionalSubscription.id == sub_id))
                if auth_id:
                    clean_sess.execute(delete(ProfessionalAuthorization).where(ProfessionalAuthorization.id == auth_id))
                if prof_id:
                    clean_sess.execute(delete(ProfessionalProfile).where(ProfessionalProfile.id == prof_id))
                user_ids = [u for u in (pro_user_id, client_user_id, fin_user_id) if u is not None]
                if user_ids:
                    clean_sess.execute(delete(User).where(User.id.in_(user_ids)))
                clean_sess.commit()
            finally:
                clean_sess.close()
