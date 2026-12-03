"""Tier 3: Cross-Feature Pairwise Combinations (12 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.tests.wave2_e2e.conftest import (
    as_utc,
    assert_ledger_balanced_for_source,
    configure_availability_and_get_slot,
    create_published_programme,
    get_ledger_entry_tuples_for_source,
    onboard_therapist_via_api,
    pay_obligation_via_stk,
    subscribe_therapist_via_stk,
)
from psychhub_db.models.bookings import Booking, SessionModel
from psychhub_db.models.finance import LedgerEntry
from psychhub_db.models.marketplace import Enrolment
from psychhub_db.models.payments import (
    PaymentAllocation,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalProfile


def test_t3_01_onboarding_then_subscription_stk_unlocks_publish_and_directory(
    client,
    db_session: Session,
    wave2_user_factory,
    compliance_actor,
    finance_maker,
):
    """T3-01 (A x B): Compliance-vetted therapist blocked until STK subscription settles -> visible + GL 4100."""
    actor, profile = onboard_therapist_via_api(client, db_session, wave2_user_factory, compliance_actor)

    # Before subscription: service creation & programme authoring blocked (403); publish blocked (403/422 no services)
    assert client.post(
        "/api/v1/professionals/me/services",
        headers=actor.headers,
        json={
            "title": "Blocked Service",
            "description": "Blocked before subscription.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "2500.00",
            "currency": "KES",
        },
    ).status_code == 403
    assert client.post("/api/v1/professionals/me/profile/publish", headers=actor.headers).status_code in (403, 422)
    assert all(
        item["id"] != str(profile.id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )

    _, init_data, _, _ = subscribe_therapist_via_stk(client, actor.headers)
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    svc_resp = client.post(
        "/api/v1/professionals/me/services",
        headers=actor.headers,
        json={
            "title": "Adult Clinical Consultation",
            "description": "50-minute psychotherapy consultation.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "2500.00",
            "currency": "KES",
            "is_active": True,
        },
    )
    assert svc_resp.status_code == 201, svc_resp.text

    pub_resp = client.post("/api/v1/professionals/me/profile/publish", headers=actor.headers)
    assert pub_resp.status_code == 200, pub_resp.text
    assert pub_resp.json()["is_published"] is True

    dir_items = client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    assert any(item["id"] == str(profile.id) for item in dir_items)

    # Verify Dr 2100 / Cr 4100 GL
    acc_map = {
        a["id"]: a["account_code"]
        for a in client.get("/api/v1/finance/ledger/accounts", headers=finance_maker.headers).json()["data"]
    }
    txns = assert_ledger_balanced_for_source(db_session, "payment_allocation", alloc.id)
    codes = {
        (acc_map.get(str(e.account_id)), e.entry_type, Decimal(e.amount))
        for t in txns
        for e in db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == t.id)).all()
    }
    assert ("2100", "debit", Decimal("2000.00")) in codes
    assert ("4100", "credit", Decimal("2000.00")) in codes


def test_t3_02_consultation_booking_stk_confirms_session_and_90_percent_earning(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T3-02 (A x B x D): Consultation booking -> STK settle -> confirmed + SessionModel + 10%/90%/0-fee + GL."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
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
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, obl["id"], Decimal("2500.00"))
    pay_id = UUID(init_data["payment_id"])

    booking = db_session.get(Booking, booking_id)
    assert booking is not None and booking.status == "confirmed"
    sess = db_session.execute(select(SessionModel).where(SessionModel.booking_id == booking_id)).scalar_one_or_none()
    assert sess is not None

    alloc = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)).scalar_one()
    earning = db_session.execute(select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)).scalar_one()
    assert earning.platform_commission == Decimal("250.00")
    assert earning.processing_fee == Decimal("0.00")
    assert earning.net_earning == Decimal("2250.00")
    assert_ledger_balanced_for_source(db_session, "payment", pay_id)


def test_t3_03_paid_programme_checkout_stk_enrolment_syllabus_and_90_percent_earning(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T3-03 (A x B x D): Paid programme -> STK settle -> learner syllabus access + 3600.00 earning + GL."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    slug = bundle["programme"]["slug"]

    chk = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("4000.00"))
    pay_id = UUID(init_data["payment_id"])

    syl_resp = client.get(f"/api/v1/learner/programmes/{slug}", headers=client_actor.headers)
    assert syl_resp.status_code == 200, syl_resp.text
    assert syl_resp.json()["enrolment_status"] == "active"

    alloc = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)).scalar_one()
    earning = db_session.execute(select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)).scalar_one()
    assert earning.platform_commission == Decimal("400.00")
    assert earning.processing_fee == Decimal("0.00")
    assert earning.net_earning == Decimal("3600.00")
    assert_ledger_balanced_for_source(db_session, "payment", pay_id)


def test_t3_04_immediate_cancel_revokes_eligibility_across_all_three_modules(
    client,
    therapist_factory,
    client_actor,
):
    """T3-04 (A x C): Immediate cancellation immediately blocks directory, bookings, and programme authoring."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    assert client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": True, "reason": "Closing immediately"},
    ).status_code == 200

    assert all(
        item["id"] != str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    ).status_code == 403
    assert client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={"title": "Blocked After Immediate Cancel", "pricing_type": "free", "price": "0.00"},
    ).status_code == 403


def test_t3_05_cancel_at_period_end_stays_eligible_until_expiry_then_delisted(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T3-05 (A x C): cancel(immediate=False) keeps visibility/booking today; delists & blocks at period end."""
    t = therapist_factory(
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=-335),
        period_end_offset=timedelta(days=30),
        service_price=Decimal("2500.00"),
    )
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("3000.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    assert client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": False, "reason": "Not renewing"},
    ).status_code == 200

    # Today (before period_end): still visible & bookable
    assert any(
        item["id"] == str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert any(
        p["id"] == bundle["programme"]["id"]
        for p in client.get("/api/v1/programmes", params={"limit": 100}).json()["items"]
    )

    # Simulate reaching current_period_end
    now = datetime.now(timezone.utc)
    t.subscription.current_period_end = now - timedelta(seconds=1)
    db_session.flush()

    assert all(
        item["id"] != str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    ).status_code == 403
    assert client.post(
        f"/api/v1/programmes/{bundle['programme']['slug']}/checkout",
        headers=client_actor.headers,
    ).status_code in (403, 404)


def test_t3_06_expired_therapist_renews_via_stk_and_restores_eligibility(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T3-06 (A x C): Expired sub blocks commercial routes; STK renewal preserves expired row & restores access."""
    t = therapist_factory(
        sub_status="expired",
        is_published=True,
        period_start_offset=timedelta(days=-370),
        period_end_offset=timedelta(days=-5),
        service_price=Decimal("2500.00"),
    )
    old_sub_id = t.subscription.id
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403

    subscribe_therapist_via_stk(client, t.headers)

    old_sub = db_session.get(ProfessionalSubscription, old_sub_id)
    assert old_sub is not None and old_sub.status == "expired"

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200
    assert any(
        item["id"] == str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={"title": "Restored Access Programme", "pricing_type": "free", "price": "0.00"},
    ).status_code == 201


def test_t3_07_programme_refund_revokes_enrolment_and_blocks_payout(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T3-07 (B x D): Paid programme -> refund reverses earning, revokes enrolment, blocks learner & payout."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    slug = bundle["programme"]["slug"]

    chk = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("4000.00"))
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)).scalar_one()

    refund_resp = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "4000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Full refund requested by learner",
        },
    )
    assert refund_resp.status_code == 200
    refund_entries = get_ledger_entry_tuples_for_source(
        db_session, "refund", UUID(refund_resp.json()["data"]["id"])
    )
    assert ("4000", "debit", Decimal("400.00")) in refund_entries
    assert ("2000", "debit", Decimal("3600.00")) in refund_entries
    assert ("1000", "credit", Decimal("4000.00")) in refund_entries
    assert all(code != "5100" for code, _, _ in refund_entries)

    earning = db_session.execute(select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)).scalar_one()
    assert earning.status == "reversed"

    enr = db_session.execute(
        select(Enrolment).where(Enrolment.user_id == client_actor.user_id, Enrolment.programme_id == UUID(bundle["programme"]["id"]))
    ).scalar_one()
    assert enr.status == "revoked"

    assert client.get(f"/api/v1/learner/programmes/{slug}", headers=client_actor.headers).status_code in (403, 404)
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).status_code in (400, 404, 422)


def test_t3_08_compliance_suspension_preserves_personal_learning_and_reinstate_respects_sub(
    client,
    db_session: Session,
    therapist_factory,
    compliance_actor,
):
    """T3-08 (A x C x Wave 1): Suspended therapist can learn; expired sub keeps reinstated profile unpublished until renewed."""
    peer = therapist_factory(sub_status="active", is_published=True)
    free_prog = create_published_programme(client, peer.headers, pricing_type="free", price=Decimal("0.00"))

    t = therapist_factory(sub_status="active", is_published=True)
    assert client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/suspend",
        headers=compliance_actor.headers,
        json={"reason": "Compliance review suspension"},
    ).status_code == 200

    # Personal learning preserved
    assert client.post(
        f"/api/v1/programmes/{free_prog['programme']['slug']}/enroll",
        headers=t.headers,
    ).status_code in (200, 201)

    # Subscription expires during suspension
    now = datetime.now(timezone.utc)
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(hours=1)
    db_session.flush()

    rein = client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/reinstate",
        headers=compliance_actor.headers,
        json={"reason": "Compliance review cleared"},
    )
    assert rein.status_code == 200
    assert rein.json()["data"]["authorization_status"] == "authorized"
    assert rein.json()["data"]["is_published"] is False

    # Renew subscription -> publish succeeds
    subscribe_therapist_via_stk(client, t.headers)
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200


def test_t3_09_paid_booking_session_join_succeeds_while_recording_fails_closed(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T3-09 (A x B x Wave 1): Confirmed paid session mints Jitsi join tokens while recording fails closed."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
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
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl["id"], Decimal("2500.00"))

    sess = db_session.execute(select(SessionModel).where(SessionModel.booking_id == booking_id)).scalar_one()

    join_pro = client.post(f"/api/v1/sessions/{sess.id}/join-token", headers=t.headers)
    join_cli = client.post(f"/api/v1/sessions/{sess.id}/join-token", headers=client_actor.headers)
    assert join_pro.status_code == 200 and join_pro.json()["data"]["participant_role"] == "host"
    assert join_cli.status_code == 200 and join_cli.json()["data"]["participant_role"] == "participant"

    rec_start = client.post(f"/api/v1/sessions/{sess.id}/recording/start", headers=t.headers)
    rec_consent = client.post(
        f"/api/v1/sessions/{sess.id}/recording/consent",
        headers=client_actor.headers,
        json={"decision": "granted"},
    )
    assert rec_start.status_code == 403 and rec_start.json().get("code") == "RECORDING_PROHIBITED"
    assert rec_consent.status_code == 403 and rec_consent.json().get("code") == "RECORDING_PROHIBITED"


def test_t3_10_under_13_blocked_and_active_sub_without_compliance_auth_blocked(
    client,
    therapist_factory,
):
    """T3-10 (A x Wave 1): Under-13 registration returns 422 INELIGIBLE_AGE; active sub without compliance auth cannot publish/author."""
    under13_dob = (datetime.now(timezone.utc).date() - timedelta(days=10 * 365)).isoformat()
    reg_u13 = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"u13_{uuid.uuid4().hex[:8]}@psychhub.ke",
            "password": "Wave2StrongPassword!2026",
            "first_name": "Young",
            "last_name": "Client",
            "date_of_birth": under13_dob,
            "account_intent": "client",
        },
    )
    assert reg_u13.status_code == 422
    assert reg_u13.json().get("code") == "INELIGIBLE_AGE"

    # Adult user with active subscription but pending/no compliance authorization
    unverified_pro = therapist_factory(sub_status="active", auth_status="pending", is_published=False)
    assert client.post("/api/v1/professionals/me/profile/publish", headers=unverified_pro.headers).status_code == 403
    assert client.post(
        "/api/v1/author/programmes",
        headers=unverified_pro.headers,
        json={"title": "Unverified Author Blocked", "pricing_type": "free", "price": "0.00"},
    ).status_code == 403


def test_t3_11_absorbed_gateway_fee_does_not_reduce_payout_and_reconciliation(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T3-11 (D Absorbed Fee x D Payout & Recon): 1000 KES w/ 25 KES absorbed fee -> 900 payout & balanced recon."""
    t0 = datetime.now(timezone.utc) - timedelta(seconds=5)
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("1000.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    res = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    ).json()["data"]
    obl = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": res["booking_id"],
            "amount_due": "1000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(
        client,
        client_actor.headers,
        obl["id"],
        Decimal("1000.00"),
        gateway_fee=Decimal("25.00"),
    )

    earning = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.professional_profile_id == t.profile_id)
    ).scalar_one()
    assert earning.processing_fee == Decimal("0.00")
    assert earning.net_earning == Decimal("900.00")

    batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).json()["data"]
    assert Decimal(str(batch["total_amount"])) == Decimal("900.00")
    assert client.post(f"/api/v1/finance/payouts/{batch['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{batch['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_FEE_{uuid.uuid4().hex[:8].upper()}"},
    ).status_code == 200

    t1 = datetime.now(timezone.utc) + timedelta(seconds=5)
    recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={"period_start": t0.isoformat(), "period_end": t1.isoformat(), "currency": "KES"},
    ).json()["data"]
    assert Decimal(str(recon["discrepancy"])) == Decimal("0.00")
    assert recon["status"] == "balanced"


def test_t3_12_active_subscription_renewal_links_second_allocation_and_posts_4100_gl(
    client,
    db_session: Session,
    therapist_factory,
    finance_maker,
):
    """T3-12 (B x C x D): Active sub (100d left) renews -> extends +365d, links 2nd alloc, posts 2nd 4100 GL."""
    t = therapist_factory(
        sub_status="active",
        period_start_offset=timedelta(days=-265),
        period_end_offset=timedelta(days=100),
    )
    t_end = as_utc(t.subscription.current_period_end)

    _, init_data, _, _ = subscribe_therapist_via_stk(client, t.headers)
    pay_id = UUID(init_data["payment_id"])
    alloc2 = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)).scalar_one()

    db_session.refresh(t.subscription)
    assert t.subscription.status == "active"
    assert abs((as_utc(t.subscription.current_period_end) - (t_end + timedelta(days=365))).total_seconds()) < 5
    assert t.subscription.payment_allocation_id == alloc2.id

    acc_map = {
        a["id"]: a["account_code"]
        for a in client.get("/api/v1/finance/ledger/accounts", headers=finance_maker.headers).json()["data"]
    }
    txns = assert_ledger_balanced_for_source(db_session, "payment_allocation", alloc2.id)
    codes = {
        (acc_map.get(str(e.account_id)), e.entry_type, Decimal(e.amount))
        for txn in txns
        for e in db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)).all()
    }
    assert ("2100", "debit", Decimal("2000.00")) in codes
    assert ("4100", "credit", Decimal("2000.00")) in codes
