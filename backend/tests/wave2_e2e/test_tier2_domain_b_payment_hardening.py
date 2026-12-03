"""Tier 2 Domain B: Payment Verification, Callback Hardening & Bypass Prevention (14 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import clear_settings_cache
from backend.tests.wave2_e2e.conftest import (
    build_stk_callback_payload,
    configure_availability_and_get_slot,
    create_published_programme,
    pay_obligation_via_stk,
    post_mpesa_callback,
    subscribe_therapist_via_stk,
)
from psychhub_db.models.bookings import Booking, SessionModel
from psychhub_db.models.finance import LedgerTransaction
from psychhub_db.models.marketplace import Enrolment
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    ProviderEvent,
    SubscriptionEvent,
)


def test_t2_b_01_unpaid_subscription_activation_bypass_blocked(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-B-01: /subscriptions/activate rejects None, fabricated UUID, and pending/unpaid allocation."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    sub_id = UUID(chk["subscription"]["id"])
    obl_id = UUID(chk["obligation_id"])

    # 1. Omitted / None payment_allocation_id
    r_none = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes", "payment_allocation_id": None},
    )
    assert r_none.status_code in (400, 402, 403, 422)

    # 2. Fabricated random UUID
    r_fake = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(uuid.uuid4())},
    )
    assert r_fake.status_code in (400, 402, 403, 404, 422)

    # 3. Allocation attached to a pending (unsettled) payment
    provider = db_session.execute(
        select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
    ).scalar_one()
    pending_pay = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-PEND-{uuid.uuid4().hex[:8].upper()}",
        provider_id=provider.id,
        payer_user_id=t.user_id,
        obligation_id=obl_id,
        amount=Decimal("2000.00"),
        currency="KES",
        payment_purpose="subscription_payment",
        status="pending",
    )
    db_session.add(pending_pay)
    db_session.flush()
    pending_alloc = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=pending_pay.id,
        obligation_id=obl_id,
        allocated_amount=Decimal("2000.00"),
        currency="KES",
    )
    db_session.add(pending_alloc)
    db_session.flush()

    r_pend = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(pending_alloc.id)},
    )
    assert r_pend.status_code in (400, 402, 403, 422)

    sub = db_session.get(ProfessionalSubscription, sub_id)
    assert sub is not None and sub.status == "pending"


@pytest.mark.parametrize("legacy_code", ["basic_pro", "standard_pro", "premium_pro", "unknown_plan"])
def test_t2_b_02_legacy_and_unknown_plans_rejected(
    client,
    db_session: Session,
    therapist_factory,
    legacy_code: str,
):
    """T2-B-02: Legacy monthly plans & unknown plan codes are rejected on checkout and activate."""
    t = therapist_factory(sub_status=None)

    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": legacy_code},
    )
    assert chk.status_code in (400, 404, 422)

    act = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={"plan_code": legacy_code, "payment_allocation_id": str(uuid.uuid4())},
    )
    assert act.status_code in (400, 402, 404, 422)

    subs = list(
        db_session.scalars(
            select(ProfessionalSubscription).where(
                ProfessionalSubscription.professional_profile_id == t.profile_id
            )
        ).all()
    )
    assert len(subs) == 0


def test_t2_b_03_cross_user_payment_reuse_and_profile_idor_blocked(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-B-03: Therapist B cannot use Therapist A's payment_allocation_id or initiate against A's obligation."""
    t_a = therapist_factory(sub_status=None)
    t_b = therapist_factory(sub_status=None)

    # Therapist A initiates checkout (for obligation IDOR) and pays another checkout
    chk_a, _, _, _ = subscribe_therapist_via_stk(client, t_a.headers)
    sub_a = db_session.get(ProfessionalSubscription, UUID(chk_a["subscription"]["id"]))
    assert sub_a is not None and sub_a.payment_allocation_id is not None

    # Therapist B tries to activate using Therapist A's settled payment_allocation_id
    reuse_resp = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t_b.headers,
        json={
            "plan_code": "therapist_annual_kes",
            "payment_allocation_id": str(sub_a.payment_allocation_id),
        },
    )
    assert reuse_resp.status_code in (403, 404, 409, 422)

    # Therapist A creates an unpaid renewal obligation; Therapist B tries to initiate payment against it
    chk_a_renew = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t_a.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]

    idor_init = client.post(
        "/api/v1/payments/initiate",
        headers=t_b.headers,
        json={
            "obligation_id": chk_a_renew["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    )
    assert idor_init.status_code in (403, 404)

    sub_b = db_session.execute(
        select(ProfessionalSubscription).where(
            ProfessionalSubscription.professional_profile_id == t_b.profile_id
        )
    ).scalar_one_or_none()
    assert sub_b is None


@pytest.mark.parametrize(
    "amount,currency",
    [
        ("0.00", "KES"),
        ("-2000.00", "KES"),
        ("1999.99", "KES"),
        ("2000.01", "KES"),
        ("2000.00", "USD"),
    ],
)
def test_t2_b_04_tampered_amount_and_currency_initiation_rejected(
    client,
    db_session: Session,
    therapist_factory,
    amount: str,
    currency: str,
):
    """T2-B-04: Zero, negative, mismatched amount, or non-KES currency initiation is rejected."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    obl_id = chk["obligation_id"]

    resp = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": obl_id,
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": amount,
            "currency": currency,
        },
    )
    assert resp.status_code in (400, 422), resp.text

    payments = list(
        db_session.scalars(
            select(Payment).where(Payment.obligation_id == UUID(obl_id))
        ).all()
    )
    assert len(payments) == 0


def test_t2_b_05_fail_closed_webhook_secret_verification(
    client,
    db_session: Session,
    therapist_factory,
    monkeypatch,
):
    """T2-B-05: Missing/wrong secret rejected; missing configured secret outside mock mode fails closed."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_data = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]

    payload = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=0,
        amount=Decimal("2000.00"),
    )

    # 1. Missing ?secret= when configured
    r_missing = post_mpesa_callback(client, payload, omit_secret=True)
    assert r_missing.status_code in (401, 403, 503)

    # 2. Wrong ?secret= on both canonical and alias routes
    r_wrong = post_mpesa_callback(client, payload, secret="invalid_secret_xyz")
    assert r_wrong.status_code in (401, 403)
    r_wrong_alias = post_mpesa_callback(
        client, payload, secret="invalid_secret_xyz", path="/api/v1/payments/callback"
    )
    assert r_wrong_alias.status_code in (401, 403)

    # 3. Missing configured webhook_secret when not in mock mode (consumer_key set, no network call made)
    monkeypatch.delenv("MPESA_WEBHOOK_SECRET", raising=False)
    monkeypatch.setenv("MPESA_CONSUMER_KEY", "non_mock_key_check_only")
    clear_settings_cache()
    r_unconfigured = post_mpesa_callback(client, payload, omit_secret=True)
    assert r_unconfigured.status_code in (401, 403, 503)

    pay = db_session.get(Payment, UUID(init_data["payment_id"]))
    sub = db_session.get(ProfessionalSubscription, UUID(chk["subscription"]["id"]))
    assert pay is not None and pay.status == "pending"
    assert sub is not None and sub.status == "pending"


def test_t2_b_06_tampered_callback_amount_and_missing_receipt_rejected(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-B-06: Callback with Amount=0/100/5000/-2000/omitted/non-numeric or missing MpesaReceiptNumber is rejected."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_data = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    co_id = init_data["checkout_request_id"]
    mr_id = init_data["merchant_request_id"]

    bad_payloads = [
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=0),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=100),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=5000),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=-2000),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=None),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount="invalid"),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=2000, omit_receipt=True),
        build_stk_callback_payload(co_id, merchant_request_id=mr_id, amount=2000, receipt_number=""),
    ]
    for p in bad_payloads:
        resp = post_mpesa_callback(client, p, secret=mpesa_webhook_secret)
        assert resp.status_code in (400, 422), f"Expected rejection, got {resp.status_code}: {resp.text}"

    pay = db_session.get(Payment, UUID(init_data["payment_id"]))
    sub = db_session.get(ProfessionalSubscription, UUID(chk["subscription"]["id"]))
    assert pay is not None and pay.status == "pending" and pay.provider_receipt_number is None
    assert sub is not None and sub.status == "pending"


def test_t2_b_07_duplicate_mpesa_receipt_number_across_two_payments_rejected(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-B-07: Reusing MpesaReceiptNumber from Payment 1 on Payment 2 is rejected (409/400)."""
    t1 = therapist_factory(sub_status=None)
    t2 = therapist_factory(sub_status=None)

    shared_receipt = f"RCPDUP{uuid.uuid4().hex[:7].upper()}"
    subscribe_therapist_via_stk(client, t1.headers, receipt_number=shared_receipt)

    chk2 = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t2.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init2 = client.post(
        "/api/v1/payments/initiate",
        headers=t2.headers,
        json={
            "obligation_id": chk2["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]

    dup_payload = build_stk_callback_payload(
        init2["checkout_request_id"],
        merchant_request_id=init2["merchant_request_id"],
        result_code=0,
        amount=Decimal("2000.00"),
        receipt_number=shared_receipt,
    )
    resp = post_mpesa_callback(client, dup_payload, secret=mpesa_webhook_secret)
    assert resp.status_code in (400, 409), resp.text

    pay2 = db_session.get(Payment, UUID(init2["payment_id"]))
    sub2 = db_session.get(ProfessionalSubscription, UUID(chk2["subscription"]["id"]))
    assert pay2 is not None and pay2.status == "pending"
    assert sub2 is not None and sub2.status == "pending"


def test_t2_b_08_replayed_callback_idempotent_and_preserves_provider_event(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-B-08: Replaying identical ResultCode=0 callback produces 1 allocation, 1 activation event, 1 GL set."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_data = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]

    payload = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=0,
        amount=Decimal("2000.00"),
    )
    r1 = post_mpesa_callback(client, payload, secret=mpesa_webhook_secret)
    assert r1.status_code == 200
    assert r1.json()["data"]["status"] == "completed"

    r2 = post_mpesa_callback(client, payload, secret=mpesa_webhook_secret)
    assert r2.status_code == 200
    assert r2.json()["data"]["status"] == "duplicate"

    pay_id = UUID(init_data["payment_id"])
    allocs = list(
        db_session.scalars(
            select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
        ).all()
    )
    assert len(allocs) == 1

    act_events = list(
        db_session.scalars(
            select(SubscriptionEvent).where(
                SubscriptionEvent.subscription_id == UUID(chk["subscription"]["id"]),
                SubscriptionEvent.event_type == "activated",
            )
        ).all()
    )
    assert len(act_events) == 1

    gl_txns_pay = list(
        db_session.scalars(
            select(LedgerTransaction).where(
                LedgerTransaction.source_document_type == "payment",
                LedgerTransaction.source_document_id == pay_id,
            )
        ).all()
    )
    gl_txns_alloc = list(
        db_session.scalars(
            select(LedgerTransaction).where(
                LedgerTransaction.source_document_type == "payment_allocation",
                LedgerTransaction.source_document_id == allocs[0].id,
            )
        ).all()
    )
    assert len(gl_txns_pay) == 1
    assert len(gl_txns_alloc) == 1  # receipt + subscription revenue recognition

    pe = db_session.execute(
        select(ProviderEvent).where(ProviderEvent.event_id == init_data["checkout_request_id"])
    ).scalar_one()
    assert pe.processing_status == "processed"


def test_t2_b_09_late_failed_callback_after_completed_does_not_downgrade(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-B-09: Delayed ResultCode=1032 failure callback never downgrades a completed payment or active sub."""
    t = therapist_factory(sub_status=None)
    chk_data, init_data, _, _ = subscribe_therapist_via_stk(client, t.headers)

    late_fail = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=1032,
        result_desc="Request cancelled by user.",
    )
    r_fail = post_mpesa_callback(client, late_fail, secret=mpesa_webhook_secret)
    assert r_fail.status_code in (200, 409)

    pay = db_session.get(Payment, UUID(init_data["payment_id"]))
    sub = db_session.get(ProfessionalSubscription, UUID(chk_data["subscription"]["id"]))
    obl = db_session.get(FinancialObligation, UUID(chk_data["obligation_id"]))
    assert pay is not None and pay.status == "completed"
    assert sub is not None and sub.status == "active"
    assert obl is not None and obl.status == "paid"


def test_t2_b_10_arbitrary_booking_confirm_reference_bypass_blocked(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    wave2_user_factory,
):
    """T2-B-10: POST /bookings/{id}/confirm rejects fake refs, pending payment refs, and cross-user IDOR."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)
    other_client = wave2_user_factory(prefix="other_client", roles=["client"])

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    ).json()["data"]
    booking_id = res["booking_id"]

    # 1. Cross-user IDOR: Client B cannot confirm Client A's booking
    idor_resp = client.post(
        f"/api/v1/bookings/{booking_id}/confirm",
        headers=other_client.headers,
        json={"payment_reference": "IDOR_ATTEMPT"},
    )
    assert idor_resp.status_code == 403, idor_resp.text

    # 2. Fake arbitrary references rejected
    for fake_ref in ["FAKE_PAID_123", "INTERNAL_SETTLEMENT", ""]:
        body = {"payment_reference": fake_ref} if fake_ref else {}
        resp = client.post(
            f"/api/v1/bookings/{booking_id}/confirm",
            headers=client_actor.headers,
            json=body,
        )
        assert resp.status_code in (400, 402, 403, 409), f"Expected rejection for {fake_ref}: {resp.text}"

    # 3. Initiated-but-pending payment reference cannot confirm booking
    obl_resp = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": booking_id,
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    )
    assert obl_resp.status_code == 201, obl_resp.text
    init_pend = client.post(
        "/api/v1/payments/initiate",
        headers=client_actor.headers,
        json={
            "obligation_id": obl_resp.json()["data"]["id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2500.00",
            "currency": "KES",
        },
    )
    assert init_pend.status_code == 202, init_pend.text
    pend_ref = init_pend.json()["data"]["payment_reference"]

    pend_confirm = client.post(
        f"/api/v1/bookings/{booking_id}/confirm",
        headers=client_actor.headers,
        json={"payment_reference": pend_ref},
    )
    assert pend_confirm.status_code in (400, 402, 403, 409), pend_confirm.text

    booking = db_session.get(Booking, UUID(booking_id))
    assert booking is not None and booking.status == "pending_payment"
    session_obj = db_session.execute(
        select(SessionModel).where(SessionModel.booking_id == booking.id)
    ).scalar_one_or_none()
    assert session_obj is None


def test_t2_b_11_internal_marketplace_events_require_auth_and_valid_allocation(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-B-11: /internal/marketplace/events/* blocks anon (401), client (403), and missing/fake allocation."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    prog_id = bundle["programme"]["id"]

    payload_base = {
        "payer_user_id": str(client_actor.user_id),
        "target_entity_id": prog_id,
        "programme_id": prog_id,
        "allocated_amount": "4000.00",
        "currency": "KES",
    }

    # Anon -> 401
    assert client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        json={**payload_base, "payment_allocation_id": str(uuid.uuid4())},
    ).status_code == 401

    # Client -> 403
    assert client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=client_actor.headers,
        json={**payload_base, "payment_allocation_id": str(uuid.uuid4())},
    ).status_code == 403

    assert client.post(
        "/api/v1/internal/marketplace/events/payment-refunded",
        headers=client_actor.headers,
        json={"payer_user_id": str(client_actor.user_id), "programme_id": prog_id},
    ).status_code == 403

    # Authorized finance_manager with missing / nonexistent payment_allocation_id
    r_missing = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_maker.headers,
        json=payload_base,
    )
    assert r_missing.status_code in (400, 404, 422)

    r_fake = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_maker.headers,
        json={**payload_base, "payment_allocation_id": str(uuid.uuid4())},
    )
    assert r_fake.status_code in (400, 404, 422)

    enr = db_session.execute(
        select(Enrolment).where(
            Enrolment.user_id == client_actor.user_id,
            Enrolment.programme_id == UUID(prog_id),
        )
    ).scalar_one_or_none()
    assert enr is None


def test_t2_b_12_same_user_cross_purpose_allocation_reuse_rejected(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-B-12: Therapist cannot reuse their own settled KES 2,000 programme or session allocation to activate subscription."""
    peer = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2000.00"))
    bundle = create_published_programme(client, peer.headers, pricing_type="paid", price=Decimal("2000.00"))
    slot_start = configure_availability_and_get_slot(client, peer.profile_id, peer.service_id, peer.headers)

    t = therapist_factory(sub_status=None)

    # 1. Therapist settles a KES 2,000 programme obligation as learner
    prog_chk = client.post(
        f"/api/v1/programmes/{bundle['programme']['slug']}/checkout",
        headers=t.headers,
    ).json()
    init_prog, _, _ = pay_obligation_via_stk(
        client, t.headers, prog_chk["financial_obligation_id"], Decimal("2000.00")
    )
    alloc_prog = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_prog["payment_id"]))
    ).scalar_one()

    # 2. Therapist settles a KES 2,000 session booking obligation as client
    res_sess = client.post(
        "/api/v1/bookings/reserve",
        headers=t.headers,
        json={
            "professional_profile_id": str(peer.profile_id),
            "service_id": str(peer.service_id),
            "start_time": slot_start,
        },
    ).json()["data"]
    obl_sess = client.post(
        "/api/v1/payments/obligations",
        headers=t.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": res_sess["booking_id"],
            "amount_due": "2000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    init_sess, _, _ = pay_obligation_via_stk(client, t.headers, obl_sess["id"], Decimal("2000.00"))
    alloc_sess = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_sess["payment_id"]))
    ).scalar_one()

    # 3. Therapist creates pending subscription checkout and attempts cross-purpose activation
    chk_sub = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    sub_id = UUID(chk_sub["subscription"]["id"])

    for bad_alloc_id in (alloc_prog.id, alloc_sess.id):
        act_resp = client.post(
            "/api/v1/finance/subscriptions/activate",
            headers=t.headers,
            json={
                "plan_code": "therapist_annual_kes",
                "payment_allocation_id": str(bad_alloc_id),
            },
        )
        assert act_resp.status_code in (400, 402, 403, 409, 422), act_resp.text

    sub = db_session.get(ProfessionalSubscription, sub_id)
    assert sub is not None and sub.status == "pending"


def test_t2_b_13_server_authoritative_obligation_pricing_tampering_rejected(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T2-B-13: POST /payments/obligations rejects tampered amount_due, <=0 amount, and non-KES currency."""
    peer = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    bundle = create_published_programme(client, peer.headers, pricing_type="paid", price=Decimal("4000.00"))
    slot_start = configure_availability_and_get_slot(client, peer.profile_id, peer.service_id, peer.headers)

    t = therapist_factory(sub_status=None)
    chk_sub = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    sub_id = chk_sub["subscription"]["id"]

    booking_id = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(peer.profile_id),
            "service_id": str(peer.service_id),
            "start_time": slot_start,
        },
    ).json()["data"]["booking_id"]

    due = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    tampered_requests = [
        (
            t.headers,
            {
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": sub_id,
                "amount_due": "1.00",
                "currency": "KES",
                "due_date": due,
            },
        ),
        (
            t.headers,
            {
                "obligation_type": "subscription_payment",
                "target_type": "subscription",
                "target_id": sub_id,
                "amount_due": "2000.00",
                "currency": "USD",
                "due_date": due,
            },
        ),
        (
            client_actor.headers,
            {
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": bundle["programme"]["id"],
                "amount_due": "1.00",
                "currency": "KES",
                "due_date": due,
            },
        ),
        (
            client_actor.headers,
            {
                "obligation_type": "programme_purchase",
                "target_type": "programme",
                "target_id": bundle["programme"]["id"],
                "amount_due": "4000.00",
                "currency": "USD",
                "due_date": due,
            },
        ),
        (
            client_actor.headers,
            {
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": booking_id,
                "amount_due": "1.00",
                "currency": "KES",
                "due_date": due,
            },
        ),
        (
            client_actor.headers,
            {
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": booking_id,
                "amount_due": "2500.00",
                "currency": "USD",
                "due_date": due,
            },
        ),
        (
            client_actor.headers,
            {
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": booking_id,
                "amount_due": "0.00",
                "currency": "KES",
                "due_date": due,
            },
        ),
    ]

    for hdrs, body in tampered_requests:
        resp = client.post("/api/v1/payments/obligations", headers=hdrs, json=body)
        assert resp.status_code in (400, 422), f"Expected rejection for {body}: {resp.text}"

    tampered_rows = list(
        db_session.scalars(
            select(FinancialObligation).where(
                (FinancialObligation.amount_due == Decimal("1.00"))
                | (FinancialObligation.currency == "USD")
            )
        ).all()
    )
    assert len(tampered_rows) == 0


def test_t2_b_14_failed_stk_callback_on_pending_payment_marks_failed_without_activating(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-B-14: ResultCode=1032 on a pending payment marks payment failed while sub & obligation stay pending."""
    t = therapist_factory(sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_data = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]

    fail_payload = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=1032,
        result_desc="Request cancelled by user.",
    )
    cb_resp = post_mpesa_callback(client, fail_payload, secret=mpesa_webhook_secret)
    assert cb_resp.status_code == 200, cb_resp.text
    assert cb_resp.json()["data"]["status"] == "failed"

    pay = db_session.get(Payment, UUID(init_data["payment_id"]))
    obl = db_session.get(FinancialObligation, UUID(chk["obligation_id"]))
    sub = db_session.get(ProfessionalSubscription, UUID(chk["subscription"]["id"]))
    assert pay is not None and pay.status == "failed"
    assert obl is not None and obl.status == "pending"
    assert sub is not None and sub.status == "pending"
    allocs = list(
        db_session.scalars(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay.id)).all()
    )
    assert len(allocs) == 0
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
