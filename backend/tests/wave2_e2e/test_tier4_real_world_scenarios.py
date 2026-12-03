"""Tier 4: Real-World Multi-Step Application Scenarios (6 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.tests.wave2_e2e.conftest import (
    as_utc,
    assert_all_posted_ledger_balanced,
    assert_ledger_balanced_for_source,
    build_stk_callback_payload,
    configure_availability_and_get_slot,
    create_published_programme,
    get_ledger_entry_tuples_for_source,
    onboard_therapist_via_api,
    pay_obligation_via_stk,
    post_mpesa_callback,
    subscribe_therapist_via_stk,
)
from psychhub_db.models.bookings import Booking, SessionModel
from psychhub_db.models.finance import LedgerEntry, LedgerTransaction
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionEvent,
)
from psychhub_db.models.professionals import ProfessionalProfile


def test_t4_01_full_practitioner_onboarding_sub_consultation_payout_reconciliation(
    client,
    db_session: Session,
    wave2_user_factory,
    compliance_actor,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T4-01: Full practitioner onboarding -> annual sub -> consultation -> payout -> reconciliation."""
    t0 = datetime.now(timezone.utc) - timedelta(seconds=5)

    # 1. Compliance onboarding via HTTP
    pro_actor, profile = onboard_therapist_via_api(client, db_session, wave2_user_factory, compliance_actor)

    # 2. Cannot create commercial service or publish before subscription
    assert client.post(
        "/api/v1/professionals/me/services",
        headers=pro_actor.headers,
        json={
            "title": "Blocked Pre-Subscription Service",
            "description": "Should require active subscription.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "3000.00",
            "currency": "KES",
        },
    ).status_code == 403
    assert client.post("/api/v1/professionals/me/profile/publish", headers=pro_actor.headers).status_code in (403, 422)

    # 3. Checkout & pay annual subscription via STK
    _, sub_init, _, _ = subscribe_therapist_via_stk(client, pro_actor.headers)
    sub_alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(sub_init["payment_id"]))
    ).scalar_one()
    assert_ledger_balanced_for_source(db_session, "payment_allocation", sub_alloc.id)

    # 4. Create service (3000 KES), publish profile, configure availability & query slots
    svc = client.post(
        "/api/v1/professionals/me/services",
        headers=pro_actor.headers,
        json={
            "title": "Clinical Psychotherapy 50m",
            "description": "Evidence-based clinical psychotherapy session.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "3000.00",
            "currency": "KES",
            "is_active": True,
        },
    ).json()
    assert client.post("/api/v1/professionals/me/profile/publish", headers=pro_actor.headers).status_code == 200
    slot_start = configure_availability_and_get_slot(client, profile.id, UUID(svc["id"]), pro_actor.headers)

    # 5. Client discovers practitioner, reserves slot, pays 3000.00 via STK
    dir_items = client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    assert any(item["id"] == str(profile.id) for item in dir_items)

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(profile.id),
            "service_id": svc["id"],
            "start_time": slot_start,
        },
    ).json()["data"]
    booking_id = UUID(res["booking_id"])

    obl = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": str(booking_id),
            "amount_due": "3000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl["id"], Decimal("3000.00"))

    # 6. Join telehealth session, verify recording fails closed, record attendance
    sess = db_session.execute(select(SessionModel).where(SessionModel.booking_id == booking_id)).scalar_one()
    assert client.post(f"/api/v1/sessions/{sess.id}/join-token", headers=pro_actor.headers).status_code == 200
    assert client.post(f"/api/v1/sessions/{sess.id}/join-token", headers=client_actor.headers).status_code == 200
    assert client.post(f"/api/v1/sessions/{sess.id}/recording/start", headers=pro_actor.headers).status_code == 403
    assert client.post(
        f"/api/v1/bookings/{booking_id}/attendance",
        headers=pro_actor.headers,
        json={"attendance_status": "attended", "attendance_notes": "Session completed smoothly."},
    ).status_code == 200

    # 7. Maker creates payout (2700.00), Checker approves, confirm mock B2C ref
    batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(profile.id), "currency": "KES"},
    ).json()["data"]
    assert Decimal(str(batch["total_amount"])) == Decimal("2700.00")
    assert client.post(f"/api/v1/finance/payouts/{batch['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{batch['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_T401_{uuid.uuid4().hex[:8].upper()}"},
    ).status_code == 200

    # 8. Reconciliation balances
    t1 = datetime.now(timezone.utc) + timedelta(seconds=5)
    recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={"period_start": t0.isoformat(), "period_end": t1.isoformat(), "currency": "KES"},
    ).json()["data"]
    assert recon["status"] == "balanced"
    assert Decimal(str(recon["discrepancy"])) == Decimal("0.00")


def test_t4_02_programme_marketplace_checkout_learning_refund_and_reversal(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T4-02: Paid programme -> checkout -> STK -> learner progress -> full refund & complete reversal."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("5000.00"))
    slug = bundle["programme"]["slug"]
    prev_slug = bundle["preview_lesson"]["slug"]
    full_slug = bundle["full_lesson"]["slug"]

    # Discovery & preview
    assert any(p["slug"] == slug for p in client.get("/api/v1/programmes", params={"limit": 100}).json()["items"])
    assert client.get(f"/api/v1/programmes/{slug}/lessons/{prev_slug}/preview").status_code == 200

    # Checkout & settle
    chk = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("5000.00"))
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)).scalar_one()

    # Learner accesses syllabus, heartbeat, complete
    assert client.get(f"/api/v1/learner/programmes/{slug}", headers=client_actor.headers).status_code == 200
    assert client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{full_slug}/heartbeat",
        headers=client_actor.headers,
        json={"progress_seconds": 45},
    ).status_code == 200
    assert client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{full_slug}/complete",
        headers=client_actor.headers,
    ).status_code == 200

    # Therapist sees 5000 / 500 comm / 0 fee / 4500 net
    earnings = client.get("/api/v1/finance/earnings", headers=t.headers).json()["data"]
    assert len(earnings) == 1
    assert Decimal(str(earnings[0]["platform_commission"])) == Decimal("500.00")
    assert Decimal(str(earnings[0]["processing_fee"])) == Decimal("0.00")
    assert Decimal(str(earnings[0]["net_earning"])) == Decimal("4500.00")

    # Full refund
    refund = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "5000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Full refund requested in scenario T4-02",
        },
    )
    assert refund.status_code == 200
    refund_entries = get_ledger_entry_tuples_for_source(
        db_session, "refund", UUID(refund.json()["data"]["id"])
    )
    assert ("4000", "debit", Decimal("500.00")) in refund_entries
    assert ("2000", "debit", Decimal("4500.00")) in refund_entries
    assert ("1000", "credit", Decimal("5000.00")) in refund_entries
    assert all(code != "5100" for code, _, _ in refund_entries)

    # Learner access revoked, earning reversed, payout batch rejected
    assert client.get(f"/api/v1/learner/programmes/{slug}", headers=client_actor.headers).status_code in (403, 404)
    db_session.refresh(db_session.execute(select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)).scalar_one())
    earning_row = db_session.execute(select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)).scalar_one()
    assert earning_row.status == "reversed"
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).status_code in (400, 404, 422)


def test_t4_03_non_shortening_renewal_cancel_at_period_end_expiry_and_resubscribe(
    client,
    db_session: Session,
    therapist_factory,
):
    """T4-03: Sub activate -> 200d elapsed -> non-shortening renewal -> cancel at period end -> expiry -> resub."""
    t = therapist_factory(sub_status=None, is_published=False)
    chk1, _, _, _ = subscribe_therapist_via_stk(client, t.headers)
    sub1_id = UUID(chk1["subscription"]["id"])
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200

    # Simulate T0 + 200d elapsed (165 days remaining)
    now = datetime.now(timezone.utc)
    sub1 = db_session.get(ProfessionalSubscription, sub1_id)
    assert sub1 is not None
    sub1.current_period_start = now - timedelta(days=200)
    sub1.current_period_end = now + timedelta(days=165)
    old_end = as_utc(sub1.current_period_end)
    db_session.flush()

    # Renew -> period_end becomes old_end + 365d (now + 530d)
    subscribe_therapist_via_stk(client, t.headers)
    db_session.refresh(sub1)
    assert abs((as_utc(sub1.current_period_end) - (old_end + timedelta(days=365))).total_seconds()) < 5

    # Cancel at period end -> remains eligible & listed today
    assert client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": False, "reason": "Will not auto-renew next cycle"},
    ).status_code == 200
    assert any(item["id"] == str(t.profile_id) for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"])

    # Simulate reaching exact period_end -> delisted & blocked
    sub1.current_period_end = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.flush()
    assert all(item["id"] != str(t.profile_id) for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"])
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403

    # Re-subscribe -> new active row, old row preserved in history
    subscribe_therapist_via_stk(client, t.headers)
    me_sub = client.get("/api/v1/finance/subscriptions/me", headers=t.headers).json()["data"]
    assert me_sub is not None and me_sub["status"] == "active"
    assert me_sub["id"] != str(sub1_id)

    db_session.refresh(sub1)
    assert sub1.status == "expired"
    events = list(
        db_session.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.professional_profile_id == t.profile_id)
        ).all()
    )
    assert len(events) >= 5


def test_t4_04_adversarial_payment_idor_replay_and_bypass_gauntlet(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    mpesa_webhook_secret,
):
    """T4-04: Attacker A & B fail all bypasses; legitimate Therapist C remains clean under replay + late fail."""
    t_b = therapist_factory(sub_status=None, is_published=False)
    t_eligible = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t_eligible.profile_id, t_eligible.service_id, t_eligible.headers)

    # Attacker A (client): activate without payment, initiate on B's obligation, call internal event
    chk_b = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t_b.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    assert client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=client_actor.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).status_code in (400, 402, 403, 404, 422)
    assert client.post(
        "/api/v1/payments/initiate",
        headers=client_actor.headers,
        json={
            "obligation_id": chk_b["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).status_code in (403, 404)
    assert client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=client_actor.headers,
        json={
            "payment_allocation_id": str(uuid.uuid4()),
            "payer_user_id": str(client_actor.user_id),
            "target_entity_id": str(uuid.uuid4()),
            "allocated_amount": "1000.00",
        },
    ).status_code == 403

    # Attacker B: profile PUT publish bypass, fake booking confirm, tampered callbacks
    client.put("/api/v1/professionals/me/profile", headers=t_b.headers, json={"is_published": True})
    assert db_session.get(ProfessionalProfile, t_b.profile_id).is_published is False

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t_eligible.profile_id),
            "service_id": str(t_eligible.service_id),
            "start_time": slot_start,
        },
    ).json()["data"]
    assert client.post(
        f"/api/v1/bookings/{res['booking_id']}/confirm",
        headers=client_actor.headers,
        json={"payment_reference": "MPESA_FAKE"},
    ).status_code in (400, 402, 403, 409)

    init_b = client.post(
        "/api/v1/payments/initiate",
        headers=t_b.headers,
        json={
            "obligation_id": chk_b["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    tampered_1 = build_stk_callback_payload(init_b["checkout_request_id"], amount=1)
    tampered_2 = build_stk_callback_payload(init_b["checkout_request_id"], amount=2000, omit_receipt=True)
    assert post_mpesa_callback(client, tampered_1, secret="wrong_secret").status_code == 401
    assert post_mpesa_callback(client, tampered_1, secret=mpesa_webhook_secret).status_code in (400, 422)
    assert post_mpesa_callback(client, tampered_2, secret=mpesa_webhook_secret).status_code in (400, 422)
    assert db_session.get(ProfessionalSubscription, UUID(chk_b["subscription"]["id"])).status == "pending"

    # Legitimate Therapist C settles, receives replay & late failure
    t_c = therapist_factory(sub_status=None)
    chk_c = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t_c.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_c = client.post(
        "/api/v1/payments/initiate",
        headers=t_c.headers,
        json={
            "obligation_id": chk_c["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    good_cb = build_stk_callback_payload(init_c["checkout_request_id"], amount=2000)
    assert post_mpesa_callback(client, good_cb, secret=mpesa_webhook_secret).status_code == 200
    assert post_mpesa_callback(client, good_cb, secret=mpesa_webhook_secret).json()["data"]["status"] == "duplicate"
    late_fail = build_stk_callback_payload(init_c["checkout_request_id"], result_code=1032, result_desc="Cancelled")
    post_mpesa_callback(client, late_fail, secret=mpesa_webhook_secret)

    sub_c = db_session.get(ProfessionalSubscription, UUID(chk_c["subscription"]["id"]))
    assert sub_c is not None and sub_c.status == "active"
    allocs_c = list(
        db_session.scalars(select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_c["payment_id"]))).all()
    )
    assert len(allocs_c) == 1


def test_t4_05_compliance_suspension_expiry_and_reinstatement_guard(
    client,
    db_session: Session,
    therapist_factory,
    compliance_actor,
):
    """T4-05: Suspend -> sub expires -> reinstate keeps profile unpublished until renewal + republish."""
    peer = therapist_factory(sub_status="active", is_published=True)
    free_prog = create_published_programme(client, peer.headers, pricing_type="free", price=Decimal("0.00"))

    t = therapist_factory(sub_status="active", is_published=True)
    create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2500.00"))

    assert client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/suspend",
        headers=compliance_actor.headers,
        json={"reason": "Regulatory documentation verification pending"},
    ).status_code == 200

    # Personal learning still allowed
    assert client.post(f"/api/v1/programmes/{free_prog['programme']['slug']}/enroll", headers=t.headers).status_code in (200, 201)

    # Subscription expires during suspension
    now = datetime.now(timezone.utc)
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(hours=2)
    db_session.flush()

    rein = client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/reinstate",
        headers=compliance_actor.headers,
        json={"reason": "Regulatory documentation cleared"},
    )
    assert rein.status_code == 200
    assert rein.json()["data"]["authorization_status"] == "authorized"
    assert rein.json()["data"]["is_published"] is False
    assert all(item["id"] != str(t.profile_id) for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"])

    # Renew & republish -> restored
    subscribe_therapist_via_stk(client, t.headers)
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200
    assert any(item["id"] == str(t.profile_id) for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"])


def test_t4_06_multi_therapist_absorbed_fees_payout_failure_recovery_and_recon(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T4-06: Two therapists settle (2500, 1505, 4000) w/ absorbed fees -> payout fail/retry -> balanced recon."""
    t0 = datetime.now(timezone.utc) - timedelta(seconds=5)
    t1 = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    t2 = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("1505.00"))

    # T1 booking 2500 (gw fee 30) + programme 4000 (gw fee 45) -> net = 2250 + 3600 = 5850
    slot1 = configure_availability_and_get_slot(client, t1.profile_id, t1.service_id, t1.headers)
    res1 = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={"professional_profile_id": str(t1.profile_id), "service_id": str(t1.service_id), "start_time": slot1},
    ).json()["data"]
    obl1 = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": res1["booking_id"],
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl1["id"], Decimal("2500.00"), gateway_fee=Decimal("30.00"))

    prog1 = create_published_programme(client, t1.headers, pricing_type="paid", price=Decimal("4000.00"))
    chk1 = client.post(f"/api/v1/programmes/{prog1['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk1["financial_obligation_id"], Decimal("4000.00"), gateway_fee=Decimal("45.00"))

    # T2 booking 1505 (10% half-up = 150.50, net = 1354.50, gw fee 20)
    slot2 = configure_availability_and_get_slot(client, t2.profile_id, t2.service_id, t2.headers)
    res2 = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={"professional_profile_id": str(t2.profile_id), "service_id": str(t2.service_id), "start_time": slot2},
    ).json()["data"]
    obl2 = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": res2["booking_id"],
            "amount_due": "1505.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl2["id"], Decimal("1505.00"), gateway_fee=Decimal("20.00"))

    t2_earn = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.professional_profile_id == t2.profile_id)
    ).scalar_one()
    assert t2_earn.platform_commission == Decimal("150.50")
    assert t2_earn.processing_fee == Decimal("0.00")
    assert t2_earn.net_earning == Decimal("1354.50")

    # T1 batch -> Maker self-approve blocked -> Checker approves -> fails -> re-batch & confirm
    b1_fail = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t1.profile_id), "currency": "KES"},
    ).json()["data"]
    assert client.post(f"/api/v1/finance/payouts/{b1_fail['id']}/approve", headers=finance_maker.headers).status_code in (403, 409)
    assert client.post(f"/api/v1/finance/payouts/{b1_fail['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{b1_fail['id']}/fail",
        headers=finance_maker.headers,
        json={"failure_reason": "Simulated Daraja B2C temporary timeout"},
    ).status_code == 200

    b1_ok = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t1.profile_id), "currency": "KES"},
    ).json()["data"]
    assert Decimal(str(b1_ok["total_amount"])) == Decimal("5850.00")
    assert client.post(f"/api/v1/finance/payouts/{b1_ok['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{b1_ok['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_T1_{uuid.uuid4().hex[:8].upper()}"},
    ).status_code == 200

    b2_ok = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t2.profile_id), "currency": "KES"},
    ).json()["data"]
    assert Decimal(str(b2_ok["total_amount"])) == Decimal("1354.50")
    assert client.post(f"/api/v1/finance/payouts/{b2_ok['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{b2_ok['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_T2_{uuid.uuid4().hex[:8].upper()}"},
    ).status_code == 200

    # All posted GL txns balanced
    all_txns = list(db_session.scalars(select(LedgerTransaction).where(LedgerTransaction.is_posted == True)).all())
    assert_all_posted_ledger_balanced(db_session, all_txns)

    t_end = datetime.now(timezone.utc) + timedelta(seconds=5)
    recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={"period_start": t0.isoformat(), "period_end": t_end.isoformat(), "currency": "KES"},
    ).json()["data"]
    assert recon["status"] == "balanced"
    assert Decimal(str(recon["discrepancy"])) == Decimal("0.00")
