"""Tier 1: Feature Coverage (Happy Paths) — 25 Tests across Domains A–D."""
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
    configure_availability_and_get_slot,
    configure_availability_and_get_slots,
    create_published_programme,
    get_ledger_entry_tuples_for_source,
    pay_obligation_via_stk,
    subscribe_therapist_via_stk,
)
from psychhub_db.models.audit import AuditEvent
from psychhub_db.models.bookings import Booking, SessionModel
from psychhub_db.models.finance import LedgerEntry, LedgerTransaction
from psychhub_db.models.marketplace import Enrolment
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionEvent,
)


# =============================================================================
# DOMAIN A: CENTRALIZED SUBSCRIPTION ELIGIBILITY & ACCESS CONTROL (6 TESTS)
# =============================================================================


def test_t1_a_01_publish_profile_and_public_directory_visibility(
    client,
    therapist_factory,
):
    """T1-A-01: Eligible therapist publishes profile, appears in directory search & detail."""
    t = therapist_factory(is_published=False, sub_status="active", service_price=Decimal("2500.00"))

    pub_resp = client.post("/api/v1/professionals/me/profile/publish", headers=t.headers)
    assert pub_resp.status_code == 200, pub_resp.text
    pub_data = pub_resp.json()
    assert pub_data["is_published"] is True
    assert str(t.profile_id) in pub_data["public_url"]

    search_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert search_resp.status_code == 200, search_resp.text
    items = search_resp.json()["items"]
    assert any(item["id"] == str(t.profile_id) for item in items)

    detail_resp = client.get(f"/api/v1/public/professionals/{t.profile_id}")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = detail_resp.json()
    assert detail["id"] == str(t.profile_id)
    assert len(detail["services"]) >= 1
    assert "storage_ref" not in detail
    assert "download_url" not in detail


def test_t1_a_02_create_and_update_service_with_active_subscription(
    client,
    therapist_factory,
):
    """T1-A-02: Eligible therapist creates and updates clinical service."""
    t = therapist_factory(sub_status="active", create_service=False)

    create_resp = client.post(
        "/api/v1/professionals/me/services",
        headers=t.headers,
        json={
            "title": "Trauma-Informed Therapy",
            "description": "50-minute specialized clinical trauma session.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "3000.00",
            "currency": "KES",
            "is_active": True,
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    svc = create_resp.json()
    assert Decimal(svc["price"]) == Decimal("3000.00")

    upd_resp = client.put(
        f"/api/v1/professionals/me/services/{svc['id']}",
        headers=t.headers,
        json={"price": "3500.00"},
    )
    assert upd_resp.status_code == 200, upd_resp.text
    assert Decimal(upd_resp.json()["price"]) == Decimal("3500.00")


def test_t1_a_03_author_publish_and_discover_paid_programme(
    client,
    therapist_factory,
):
    """T1-A-03: Eligible therapist authors, publishes, and exposes paid programme + preview lesson."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    prog = bundle["programme"]
    prev_lesson = bundle["preview_lesson"]

    list_resp = client.get("/api/v1/programmes", params={"limit": 100})
    assert list_resp.status_code == 200, list_resp.text
    assert any(p["id"] == prog["id"] for p in list_resp.json()["items"])

    detail_resp = client.get(f"/api/v1/programmes/{prog['slug']}")
    assert detail_resp.status_code == 200, detail_resp.text
    detail = detail_resp.json()
    assert detail["publication_status"] == "published"
    lessons = detail["modules"][0]["lessons"]
    for lesson in lessons:
        assert "body_content" not in lesson
        assert "media_storage_ref" not in lesson

    preview_resp = client.get(
        f"/api/v1/programmes/{prog['slug']}/lessons/{prev_lesson['slug']}/preview"
    )
    assert preview_resp.status_code == 200, preview_resp.text
    assert preview_resp.json()["body_content"] == "Welcome preview lesson content."


def test_t1_a_04_free_enrolment_and_paid_programme_checkout(
    client,
    therapist_factory,
    client_actor,
):
    """T1-A-04: Client enrolls in free programme and initiates paid programme checkout."""
    t = therapist_factory(sub_status="active", is_published=True)
    free_bundle = create_published_programme(client, t.headers, pricing_type="free", price=Decimal("0.00"))
    paid_bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))

    free_resp = client.post(
        f"/api/v1/programmes/{free_bundle['programme']['slug']}/enroll",
        headers=client_actor.headers,
    )
    assert free_resp.status_code == 201, free_resp.text
    assert free_resp.json()["status"] == "active"
    assert free_resp.json()["enrolment_type"] == "free"

    paid_resp = client.post(
        f"/api/v1/programmes/{paid_bundle['programme']['slug']}/checkout",
        headers=client_actor.headers,
    )
    assert paid_resp.status_code in (200, 201), paid_resp.text
    chk = paid_resp.json()
    assert chk["status"] == "pending_payment"
    assert Decimal(str(chk["amount"])) == Decimal("4000.00")
    assert chk["currency"] == "KES"
    assert chk["financial_obligation_id"] is not None


def test_t1_a_05_availability_slot_reserve_and_booking_negotiation(
    client,
    therapist_factory,
    client_actor,
    wave2_user_factory,
):
    """T1-A-05: Eligible therapist availability services/slots, reserve hold, and booking negotiation."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    second_client = wave2_user_factory(prefix="client2", roles=["client"])

    svc_resp = client.get(f"/api/v1/availability/professionals/{t.profile_id}/services")
    assert svc_resp.status_code == 200, svc_resp.text
    assert len(svc_resp.json()["data"]) >= 1

    slots = configure_availability_and_get_slots(client, t.profile_id, t.service_id, t.headers)
    assert len(slots) >= 4

    # Client 1 direct slot reservation
    res_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slots[0]["start_time"],
        },
    )
    assert res_resp.status_code == 201, res_resp.text
    hold = res_resp.json()["data"]
    assert hold["status"] == "reserved"
    assert hold["hold_duration_seconds"] == 900

    # Client 2 async booking request -> accept
    req1_resp = client.post(
        "/api/v1/bookings/request",
        headers=second_client.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slots[1]["start_time"],
            "client_note": "Prefer afternoon consultation.",
        },
    )
    assert req1_resp.status_code == 201, req1_resp.text
    req1_id = req1_resp.json()["data"]["id"]

    acc_resp = client.post(f"/api/v1/bookings/{req1_id}/accept", headers=t.headers, json={})
    assert acc_resp.status_code == 200, acc_resp.text
    assert acc_resp.json()["data"]["status"] == "approved"

    # Second booking request -> counter-propose -> counter accept
    req2_resp = client.post(
        "/api/v1/bookings/request",
        headers=second_client.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slots[2]["start_time"],
        },
    )
    assert req2_resp.status_code == 201, req2_resp.text
    req2_id = req2_resp.json()["data"]["id"]

    cp_resp = client.post(
        f"/api/v1/bookings/{req2_id}/counter-propose",
        headers=t.headers,
        json={"proposed_start_time": slots[3]["start_time"], "therapist_note": "Shifted by 1 hour"},
    )
    assert cp_resp.status_code == 200, cp_resp.text
    assert cp_resp.json()["data"]["status"] == "counter_proposed"

    ca_resp = client.post(
        f"/api/v1/bookings/{req2_id}/counter/accept",
        headers=second_client.headers,
        json={"selected_start_time": slots[3]["start_time"]},
    )
    assert ca_resp.status_code == 200, ca_resp.text
    assert ca_resp.json()["data"]["status"] == "approved"


def test_t1_a_06_reinstate_suspended_practice_with_active_subscription(
    client,
    therapist_factory,
    compliance_actor,
):
    """T1-A-06: Reinstating suspended therapist with active subscription restores directory visibility."""
    t = therapist_factory(sub_status="active", is_published=True)

    susp_resp = client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/suspend",
        headers=compliance_actor.headers,
        json={
            "reason": "Temporary compliance documentation audit.",
            "disciplinary_reference": "KMPDC-2026-001",
            "notify_practitioner": True,
        },
    )
    assert susp_resp.status_code == 200, susp_resp.text
    assert susp_resp.json()["data"]["is_published"] is False

    rein_resp = client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/reinstate",
        headers=compliance_actor.headers,
        json={
            "reason": "Compliance documentation verified and cleared.",
            "clearance_reference": "CLR-2026-001",
        },
    )
    assert rein_resp.status_code == 200, rein_resp.text
    rein_data = rein_resp.json()["data"]
    assert rein_data["authorization_status"] == "authorized"
    assert rein_data["is_published"] is True

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert dir_resp.status_code == 200
    assert any(item["id"] == str(t.profile_id) for item in dir_resp.json()["items"])


# =============================================================================
# DOMAIN B: PAYMENT VERIFICATION & SUBSCRIPTION ACTIVATION (6 TESTS)
# =============================================================================


def test_t1_b_01_annual_plan_listing_and_pending_checkout(
    client,
    therapist_factory,
):
    """T1-B-01: Only therapist_annual_kes is active; checkout starts pending with KES 2,000 obligation."""
    t = therapist_factory(sub_status=None)

    plans_resp = client.get("/api/v1/finance/subscription-plans")
    assert plans_resp.status_code == 200, plans_resp.text
    plans = plans_resp.json()["data"]
    assert len(plans) == 1
    assert plans[0]["plan_code"] == "therapist_annual_kes"
    assert Decimal(str(plans[0]["price"])) == Decimal("2000.00")
    assert plans[0]["billing_interval"] == "annual"

    chk_resp = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    )
    assert chk_resp.status_code == 201, chk_resp.text
    chk = chk_resp.json()["data"]
    assert chk["subscription"]["status"] == "pending"
    assert Decimal(str(chk["amount_due"])) == Decimal("2000.00")
    assert chk["currency"] == "KES"
    assert chk["duration_days"] == 365

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"] is None


def test_t1_b_02_stk_push_and_verified_callback_activates_annual_sub(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T1-B-02: STK initiation + verified callback activates subscription for 365 days & settles obligation."""
    t = therapist_factory(sub_status=None)
    chk_data, init_data, cb_data, rcp = subscribe_therapist_via_stk(client, t.headers)

    assert cb_data["ResultCode"] == 0
    assert cb_data["data"]["status"] == "completed"

    status_resp = client.get(f"/api/v1/payments/{init_data['payment_id']}/status", headers=t.headers)
    assert status_resp.status_code == 200, status_resp.text
    assert status_resp.json()["data"]["status"] == "completed"

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200, me_resp.text
    sub_data = me_resp.json()["data"]
    assert sub_data is not None
    assert sub_data["status"] == "active"
    assert sub_data["payment_allocation_id"] is not None

    start_dt = datetime.fromisoformat(sub_data["current_period_start"])
    end_dt = datetime.fromisoformat(sub_data["current_period_end"])
    assert (end_dt - start_dt).days == 365

    obligation = db_session.get(FinancialObligation, UUID(chk_data["obligation_id"]))
    assert obligation is not None and obligation.status == "paid"
    payment = db_session.get(Payment, UUID(init_data["payment_id"]))
    assert payment is not None and payment.provider_receipt_number == rcp


def test_t1_b_03_activate_subscription_with_settled_allocation(
    client,
    db_session: Session,
    therapist_factory,
):
    """T1-B-03: Activate pending subscription using an existing verified settled PaymentAllocation."""
    t = therapist_factory(sub_status=None)
    chk_resp = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    )
    assert chk_resp.status_code == 201
    chk = chk_resp.json()["data"]
    obligation = db_session.get(FinancialObligation, UUID(chk["obligation_id"]))
    assert obligation is not None

    provider = db_session.execute(
        select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
    ).scalar_one()
    now = datetime.now(timezone.utc)
    payment = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-SETTLED-{uuid.uuid4().hex[:8].upper()}",
        provider_id=provider.id,
        payer_user_id=t.user_id,
        obligation_id=obligation.id,
        checkout_request_id=f"ws_CO_{uuid.uuid4().hex[:12]}",
        merchant_request_id=f"MR-{uuid.uuid4().hex[:8]}",
        provider_receipt_number=f"RCP{uuid.uuid4().hex[:9].upper()}",
        amount=Decimal("2000.00"),
        currency="KES",
        payment_purpose="subscription_payment",
        status="completed",
    )
    db_session.add(payment)
    db_session.flush()

    alloc = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=payment.id,
        obligation_id=obligation.id,
        allocated_amount=Decimal("2000.00"),
        currency="KES",
        allocated_at=now,
    )
    db_session.add(alloc)
    obligation.amount_paid = Decimal("2000.00")
    obligation.status = "paid"
    db_session.flush()

    act_resp = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={
            "plan_code": "therapist_annual_kes",
            "payment_allocation_id": str(alloc.id),
        },
    )
    assert act_resp.status_code == 200, act_resp.text
    sub_data = act_resp.json()["data"]
    assert sub_data["status"] == "active"
    assert sub_data["payment_allocation_id"] == str(alloc.id)
    start_dt = datetime.fromisoformat(sub_data["current_period_start"])
    end_dt = datetime.fromisoformat(sub_data["current_period_end"])
    assert (end_dt - start_dt).days == 365

    events = list(
        db_session.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == UUID(sub_data["id"]))
        ).all()
    )
    assert any(ev.event_type == "activated" and ev.new_status == "active" for ev in events)


def test_t1_b_04_paid_programme_stk_settlement_activates_enrolment(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T1-B-04: Paid programme checkout -> initiate -> STK callback activates learner enrolment."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    slug = bundle["programme"]["slug"]

    chk_resp = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_actor.headers)
    assert chk_resp.status_code in (200, 201), chk_resp.text
    obl_id = chk_resp.json()["financial_obligation_id"]

    pay_obligation_via_stk(client, client_actor.headers, obl_id, Decimal("4000.00"))

    acc_resp = client.get(f"/api/v1/programmes/{slug}/access", headers=client_actor.headers)
    assert acc_resp.status_code == 200, acc_resp.text
    assert acc_resp.json()["is_entitled"] is True

    enrol_resp = client.get("/api/v1/learner/enrolments", headers=client_actor.headers)
    assert enrol_resp.status_code == 200, enrol_resp.text
    items = enrol_resp.json()
    assert any(item["programme_slug"] == slug and item["status"] == "active" for item in items)

    enrolment = db_session.execute(
        select(Enrolment).where(
            Enrolment.user_id == client_actor.user_id,
            Enrolment.programme_id == UUID(bundle["programme"]["id"]),
        )
    ).scalar_one()
    assert enrolment.payment_allocation_id is not None


def test_t1_b_05_booking_stk_settlement_confirms_and_provisions_session(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T1-B-05: Booking reserve -> session obligation -> STK callback confirms booking & creates SessionModel."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    res_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    )
    assert res_resp.status_code == 201, res_resp.text
    booking_id = res_resp.json()["data"]["booking_id"]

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
    obl_id = obl_resp.json()["data"]["id"]

    _, _, rcp = pay_obligation_via_stk(client, client_actor.headers, obl_id, Decimal("2500.00"))

    booking = db_session.get(Booking, UUID(booking_id))
    assert booking is not None and booking.status == "confirmed"
    session_obj = db_session.execute(
        select(SessionModel).where(SessionModel.booking_id == booking.id)
    ).scalar_one_or_none()
    assert session_obj is not None

    # Idempotent confirm with settled reference returns 200 OK
    conf_resp = client.post(
        f"/api/v1/bookings/{booking_id}/confirm",
        headers=client_actor.headers,
        json={"payment_reference": rcp},
    )
    assert conf_resp.status_code == 200, conf_resp.text
    assert conf_resp.json()["data"]["status"] == "confirmed"
    assert conf_resp.json()["data"]["session_id"] == str(session_obj.id)


def test_t1_b_06_internal_payment_allocated_event_creates_enrolment(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T1-B-06: Authorized finance_manager invokes internal payment-allocated with valid allocation."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    prog_id = UUID(bundle["programme"]["id"])

    obl_resp = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "programme_purchase",
            "target_type": "programme",
            "target_id": str(prog_id),
            "amount_due": "4000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        },
    )
    assert obl_resp.status_code == 201
    obl_id = UUID(obl_resp.json()["data"]["id"])

    provider = db_session.execute(
        select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")
    ).scalar_one()
    payment = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-INT-{uuid.uuid4().hex[:8].upper()}",
        provider_id=provider.id,
        payer_user_id=client_actor.user_id,
        obligation_id=obl_id,
        amount=Decimal("4000.00"),
        currency="KES",
        payment_purpose="programme_purchase",
        status="completed",
        provider_receipt_number=f"RCP{uuid.uuid4().hex[:9].upper()}",
    )
    db_session.add(payment)
    db_session.flush()
    alloc = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=payment.id,
        obligation_id=obl_id,
        allocated_amount=Decimal("4000.00"),
        currency="KES",
    )
    db_session.add(alloc)
    db_session.flush()

    ev_resp = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_maker.headers,
        json={
            "payment_allocation_id": str(alloc.id),
            "financial_obligation_id": str(obl_id),
            "payer_user_id": str(client_actor.user_id),
            "target_entity_id": str(prog_id),
            "programme_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert ev_resp.status_code == 200, ev_resp.text
    assert ev_resp.json()["status"] == "active"

    enrolment = db_session.execute(
        select(Enrolment).where(
            Enrolment.user_id == client_actor.user_id,
            Enrolment.programme_id == prog_id,
        )
    ).scalar_one()
    assert enrolment.payment_allocation_id == alloc.id


# =============================================================================
# DOMAIN C: SUBSCRIPTION LIFECYCLE ENGINE (6 TESTS)
# =============================================================================


def test_t1_c_01_pending_to_active_lifecycle_on_verified_payment(
    client,
    therapist_factory,
):
    """T1-C-01: Pending checkout is ineligible; STK payment transitions to active with 365d window."""
    t = therapist_factory(sub_status=None)
    chk_resp = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    )
    assert chk_resp.status_code == 201
    chk = chk_resp.json()["data"]

    me_before = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_before.status_code == 200
    assert me_before.json()["data"] is None
    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403

    pay_obligation_via_stk(client, t.headers, chk["obligation_id"], Decimal("2000.00"))

    me_after = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_after.status_code == 200
    sub = me_after.json()["data"]
    assert sub["status"] == "active"
    assert sub["cancel_at_period_end"] is False
    assert as_utc(datetime.fromisoformat(sub["current_period_start"])) <= datetime.now(timezone.utc)
    assert as_utc(datetime.fromisoformat(sub["current_period_end"])) > datetime.now(timezone.utc)


def test_t1_c_02_cancel_at_period_end_preserves_eligibility_until_expiry(
    client,
    db_session: Session,
    therapist_factory,
):
    """T1-C-02: Cancel(immediate=False) sets cancel_at_period_end=True and retains eligibility until period end."""
    t = therapist_factory(
        sub_status="active",
        period_start_offset=timedelta(days=-185),
        period_end_offset=timedelta(days=180),
    )
    orig_end = as_utc(t.subscription.current_period_end)

    cancel_resp = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": False, "reason": "Switching practice schedule"},
    )
    assert cancel_resp.status_code == 200, cancel_resp.text
    sub_data = cancel_resp.json()["data"]
    assert sub_data["status"] == "active"
    assert sub_data["cancel_at_period_end"] is True
    assert sub_data["cancelled_at"] is not None
    assert abs((as_utc(datetime.fromisoformat(sub_data["current_period_end"])) - orig_end).total_seconds()) < 2

    # Still eligible until period_end
    pub_resp = client.post("/api/v1/professionals/me/profile/publish", headers=t.headers)
    assert pub_resp.status_code == 200

    ev = db_session.execute(
        select(SubscriptionEvent).where(
            SubscriptionEvent.subscription_id == t.subscription.id,
            SubscriptionEvent.event_type == "cancelled",
        )
    ).scalar_one_or_none()
    assert ev is not None


def test_t1_c_03_immediate_cancel_revokes_eligibility_immediately(
    client,
    therapist_factory,
):
    """T1-C-03: Cancel(immediate=True) marks cancelled and blocks commercial actions immediately."""
    t = therapist_factory(
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=-185),
        period_end_offset=timedelta(days=180),
    )

    cancel_resp = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": True, "reason": "Closing clinical practice"},
    )
    assert cancel_resp.status_code == 200, cancel_resp.text
    sub_data = cancel_resp.json()["data"]
    assert sub_data["status"] == "cancelled"
    assert sub_data["cancelled_at"] is not None

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"] is None

    pub_resp = client.post("/api/v1/professionals/me/profile/publish", headers=t.headers)
    assert pub_resp.status_code == 403


def test_t1_c_04_renewal_extends_active_period_without_shortening(
    client,
    db_session: Session,
    therapist_factory,
):
    """T1-C-04: Renewing active sub with 100d left extends to T_end + 365 days without shortening."""
    t = therapist_factory(
        sub_status="active",
        period_start_offset=timedelta(days=-265),
        period_end_offset=timedelta(days=100),
    )
    t_end_before = as_utc(t.subscription.current_period_end)

    subscribe_therapist_via_stk(client, t.headers)

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    sub_data = me_resp.json()["data"]
    assert sub_data["status"] == "active"

    new_end = as_utc(datetime.fromisoformat(sub_data["current_period_end"]))
    expected_end = t_end_before + timedelta(days=365)
    assert abs((new_end - expected_end).total_seconds()) < 5

    active_rows = list(
        db_session.scalars(
            select(ProfessionalSubscription).where(
                ProfessionalSubscription.professional_profile_id == t.profile_id,
                ProfessionalSubscription.status == "active",
            )
        ).all()
    )
    assert len(active_rows) == 1

    renew_ev = db_session.execute(
        select(SubscriptionEvent).where(
            SubscriptionEvent.subscription_id == t.subscription.id,
            SubscriptionEvent.event_type == "renewed",
        )
    ).scalar_one_or_none()
    assert renew_ev is not None
    assert renew_ev.old_period_end is not None and renew_ev.new_period_end is not None


def test_t1_c_05_resubscribe_after_expired_preserves_history(
    client,
    db_session: Session,
    therapist_factory,
):
    """T1-C-05: Re-subscribing after prior expired sub creates new active sub & preserves expired row."""
    t = therapist_factory(
        sub_status="expired",
        period_start_offset=timedelta(days=-395),
        period_end_offset=timedelta(days=-30),
    )
    old_sub_id = t.subscription.id

    subscribe_therapist_via_stk(client, t.headers)

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    sub_data = me_resp.json()["data"]
    assert sub_data is not None
    assert sub_data["status"] == "active"
    assert sub_data["id"] != str(old_sub_id)

    old_sub = db_session.get(ProfessionalSubscription, old_sub_id)
    assert old_sub is not None and old_sub.status == "expired"


def test_t1_c_06_immutable_subscription_and_audit_event_trail(
    client,
    db_session: Session,
    therapist_factory,
):
    """T1-C-06: Checkout -> activate -> renew -> cancel(immediate=False) records full event trail."""
    t = therapist_factory(sub_status=None)
    # 1. Checkout + activate
    chk1, _, _, _ = subscribe_therapist_via_stk(client, t.headers)
    sub_id = UUID(chk1["subscription"]["id"])
    # 2. Renewal
    subscribe_therapist_via_stk(client, t.headers)
    # 3. Cancel at period end
    cancel_resp = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={"immediate": False, "reason": "Annual cycle complete"},
    )
    assert cancel_resp.status_code == 200

    events = list(
        db_session.scalars(
            select(SubscriptionEvent)
            .where(SubscriptionEvent.subscription_id == sub_id)
            .order_by(SubscriptionEvent.created_at.asc())
        ).all()
    )
    event_types = [e.event_type for e in events]
    assert "created_pending" in event_types
    assert "activated" in event_types
    assert "renewed" in event_types
    assert "cancelled" in event_types

    audits = list(
        db_session.scalars(
            select(AuditEvent).where(
                AuditEvent.resource_type == "professional_subscription",
                AuditEvent.resource_id == str(sub_id),
            )
        ).all()
    )
    assert len(audits) >= 3


# =============================================================================
# DOMAIN D: FINANCE, COMMISSION, LEDGER, REFUNDS, PAYOUTS & RECON (7 TESTS)
# =============================================================================


def test_t1_d_01_commission_rules_and_10_percent_zero_fee_calculation(client):
    """T1-D-01: Active commission rules are 10.00% only; session/programme/booking calc uses 10%/90%/0 fee."""
    rules_resp = client.get("/api/v1/finance/commissions/rules")
    assert rules_resp.status_code == 200, rules_resp.text
    rules = rules_resp.json()["data"]
    assert len(rules) >= 2
    for r in rules:
        assert r["is_active"] is True
        assert Decimal(str(r["percentage_rate"])) == Decimal("10.00")

    for ttype, gross, exp_comm, exp_net in [
        ("session", "2500.00", Decimal("250.00"), Decimal("2250.00")),
        ("programme", "4000.00", Decimal("400.00"), Decimal("3600.00")),
        ("booking", "2500.00", Decimal("250.00"), Decimal("2250.00")),
    ]:
        calc_resp = client.post(
            "/api/v1/finance/commissions/calculate",
            json={"target_type": ttype, "gross_amount": gross, "currency": "KES"},
        )
        assert calc_resp.status_code == 200, calc_resp.text
        c = calc_resp.json()["data"]
        assert Decimal(str(c["percentage_rate"])) == Decimal("10.00")
        assert Decimal(str(c["platform_commission"])) == exp_comm
        assert Decimal(str(c["processing_fee"])) == Decimal("0.00")
        assert Decimal(str(c["net_earning"])) == exp_net


def test_t1_d_02_earnings_and_absorbed_gateway_fee_ledger_posting(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T1-D-02: Session (w/ absorbed gateway fee) & programme settle with 10%/90%/0-fee & Account 5000 GL."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    # 1. Booking reserve & settle with absorbed gateway fee 35.00 KES
    res_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    )
    assert res_resp.status_code == 201
    booking_id = res_resp.json()["data"]["booking_id"]
    obl_s_resp = client.post(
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
    assert obl_s_resp.status_code == 201
    init_s, _, _ = pay_obligation_via_stk(
        client,
        client_actor.headers,
        obl_s_resp.json()["data"]["id"],
        Decimal("2500.00"),
        gateway_fee=Decimal("35.00"),
    )

    # 2. Paid programme checkout & settle
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    chk_p = client.post(
        f"/api/v1/programmes/{bundle['programme']['slug']}/checkout",
        headers=client_actor.headers,
    )
    assert chk_p.status_code in (200, 201)
    init_p, _, _ = pay_obligation_via_stk(
        client,
        client_actor.headers,
        chk_p.json()["financial_obligation_id"],
        Decimal("4000.00"),
    )

    # 3. Verify earnings via API
    earn_resp = client.get("/api/v1/finance/earnings", headers=t.headers)
    assert earn_resp.status_code == 200, earn_resp.text
    earnings = earn_resp.json()["data"]
    assert len(earnings) == 2
    by_type = {e["source_type"]: e for e in earnings}
    assert Decimal(str(by_type["session"]["gross_amount"])) == Decimal("2500.00")
    assert Decimal(str(by_type["session"]["platform_commission"])) == Decimal("250.00")
    assert Decimal(str(by_type["session"]["processing_fee"])) == Decimal("0.00")
    assert Decimal(str(by_type["session"]["net_earning"])) == Decimal("2250.00")

    assert Decimal(str(by_type["programme"]["gross_amount"])) == Decimal("4000.00")
    assert Decimal(str(by_type["programme"]["platform_commission"])) == Decimal("400.00")
    assert Decimal(str(by_type["programme"]["processing_fee"])) == Decimal("0.00")
    assert Decimal(str(by_type["programme"]["net_earning"])) == Decimal("3600.00")

    # 4. Verify GL accounts & transactions via API + Account 5000 debit
    acc_resp = client.get("/api/v1/finance/ledger/accounts", headers=finance_maker.headers)
    assert acc_resp.status_code == 200
    acct_id_to_code = {a["id"]: a["account_code"] for a in acc_resp.json()["data"]}
    assert "5000" in acct_id_to_code.values()

    txn_resp = client.get("/api/v1/finance/ledger/transactions", headers=finance_maker.headers, params={"limit": 100})
    assert txn_resp.status_code == 200
    txns = txn_resp.json()["data"]
    s_pay_id = init_s["payment_id"]
    p_pay_id = init_p["payment_id"]
    relevant = [tx for tx in txns if tx["source_document_id"] in (s_pay_id, p_pay_id)]
    assert len(relevant) >= 2

    found_5000_debit = False
    found_1000_gw_credit = False
    for tx in relevant:
        assert tx["is_posted"] is True
        dr = sum(Decimal(str(e["amount"])) for e in tx["entries"] if e["entry_type"] == "debit")
        cr = sum(Decimal(str(e["amount"])) for e in tx["entries"] if e["entry_type"] == "credit")
        assert dr == cr
        for e in tx["entries"]:
            if acct_id_to_code.get(e["account_id"]) == "5000" and e["entry_type"] == "debit":
                assert Decimal(str(e["amount"])) == Decimal("35.00")
                found_5000_debit = True
            if (
                tx["source_document_id"] == s_pay_id
                and acct_id_to_code.get(e["account_id"]) == "1000"
                and e["entry_type"] == "credit"
                and Decimal(str(e["amount"])) == Decimal("35.00")
            ):
                found_1000_gw_credit = True
    assert found_5000_debit, "Expected Account 5000 debit for absorbed gateway fee"
    assert found_1000_gw_credit, "Expected Account 1000 credit for absorbed gateway fee"

    # Explicit GL legs: receipt + absorbed gateway fee (payment) and commission/payable recognition (payment_allocation)
    s_alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(s_pay_id))
    ).scalar_one()
    p_alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(p_pay_id))
    ).scalar_one()

    s_pay_entries = get_ledger_entry_tuples_for_source(db_session, "payment", UUID(s_pay_id))
    assert ("1000", "debit", Decimal("2500.00")) in s_pay_entries
    assert ("2100", "credit", Decimal("2500.00")) in s_pay_entries
    assert ("5000", "debit", Decimal("35.00")) in s_pay_entries
    assert ("1000", "credit", Decimal("35.00")) in s_pay_entries

    s_alloc_entries = get_ledger_entry_tuples_for_source(db_session, "payment_allocation", s_alloc.id)
    assert ("2100", "debit", Decimal("2500.00")) in s_alloc_entries
    assert ("4000", "credit", Decimal("250.00")) in s_alloc_entries
    assert ("2000", "credit", Decimal("2250.00")) in s_alloc_entries

    p_pay_entries = get_ledger_entry_tuples_for_source(db_session, "payment", UUID(p_pay_id))
    assert ("1000", "debit", Decimal("4000.00")) in p_pay_entries
    assert ("2100", "credit", Decimal("4000.00")) in p_pay_entries

    p_alloc_entries = get_ledger_entry_tuples_for_source(db_session, "payment_allocation", p_alloc.id)
    assert ("2100", "debit", Decimal("4000.00")) in p_alloc_entries
    assert ("4000", "credit", Decimal("400.00")) in p_alloc_entries
    assert ("2000", "credit", Decimal("3600.00")) in p_alloc_entries


def test_t1_d_03_subscription_revenue_gl_2100_to_4100_no_earning(
    client,
    db_session: Session,
    therapist_factory,
    finance_maker,
):
    """T1-D-03: Subscription payment posts Dr 2100 / Cr 4100 (2,000.00 KES) and creates zero ProfessionalEarning."""
    t = therapist_factory(sub_status=None)
    _, init_data, _, _ = subscribe_therapist_via_stk(client, t.headers)
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    earnings = list(
        db_session.scalars(
            select(ProfessionalEarning).where(ProfessionalEarning.professional_profile_id == t.profile_id)
        ).all()
    )
    assert len(earnings) == 0

    acc_resp = client.get("/api/v1/finance/ledger/accounts", headers=finance_maker.headers)
    code_by_id = {a["id"]: a["account_code"] for a in acc_resp.json()["data"]}
    txns_pay = assert_ledger_balanced_for_source(db_session, "payment", pay_id)
    txns_alloc = assert_ledger_balanced_for_source(db_session, "payment_allocation", alloc.id)

    has_2100_dr = False
    has_4100_cr = False
    for txn in txns_pay + txns_alloc:
        for entry in db_session.scalars(select(LedgerEntry).where(LedgerEntry.transaction_id == txn.id)).all():
            code = code_by_id.get(str(entry.account_id))
            if code == "2100" and entry.entry_type == "debit" and Decimal(entry.amount) == Decimal("2000.00"):
                has_2100_dr = True
            if code == "4100" and entry.entry_type == "credit" and Decimal(entry.amount) == Decimal("2000.00"):
                has_4100_cr = True
    assert has_2100_dr and has_4100_cr


def test_t1_d_04_payout_maker_checker_approve_confirm_and_gl(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T1-D-04: Maker batch -> Checker approve -> confirm settles payout, marks earnings paid_out, posts GL."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    # Booking + Programme earnings = 2250 + 3600 = 5850.00 KES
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
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl["id"], Decimal("2500.00"))

    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("4000.00"))

    batch_resp = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert batch_resp.status_code == 201, batch_resp.text
    payout = batch_resp.json()["data"]
    assert payout["status"] == "scheduled"
    assert Decimal(str(payout["total_amount"])) == Decimal("5850.00")

    app_resp = client.post(
        f"/api/v1/finance/payouts/{payout['id']}/approve",
        headers=finance_checker.headers,
    )
    assert app_resp.status_code == 200, app_resp.text
    assert app_resp.json()["data"]["status"] == "processing"

    ref = f"B2C_MOCK_{uuid.uuid4().hex[:8].upper()}"
    conf_resp = client.post(
        f"/api/v1/finance/payouts/{payout['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": ref},
    )
    assert conf_resp.status_code == 200, conf_resp.text
    assert conf_resp.json()["data"]["status"] == "completed"

    earnings = list(
        db_session.scalars(
            select(ProfessionalEarning).where(ProfessionalEarning.professional_profile_id == t.profile_id)
        ).all()
    )
    assert len(earnings) == 2 and all(e.status == "paid_out" for e in earnings)
    payout_entries = get_ledger_entry_tuples_for_source(db_session, "payout", UUID(payout["id"]))
    assert ("2000", "debit", Decimal("5850.00")) in payout_entries
    assert ("1000", "credit", Decimal("5850.00")) in payout_entries


def test_t1_d_05_small_payout_below_1000_kes_allowed_daily(
    client,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T1-D-05: Payout below legacy KES 1,000 floor (225.00 KES net) succeeds cleanly (daily, no min floor)."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("250.00"))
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
            "amount_due": "250.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]
    pay_obligation_via_stk(client, client_actor.headers, obl["id"], Decimal("250.00"))

    batch_resp = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert batch_resp.status_code == 201, batch_resp.text
    payout = batch_resp.json()["data"]
    assert Decimal(str(payout["total_amount"])) == Decimal("225.00")

    assert client.post(f"/api/v1/finance/payouts/{payout['id']}/approve", headers=finance_checker.headers).status_code == 200
    conf_resp = client.post(
        f"/api/v1/finance/payouts/{payout['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_SMALL_{uuid.uuid4().hex[:8].upper()}"},
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["data"]["status"] == "completed"


def test_t1_d_06_payout_failure_restores_earnings_to_available(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T1-D-06: Failing a processing payout restores linked earnings to available for future payout."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2000.00"))
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))

    batch_resp = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert batch_resp.status_code == 201
    payout_id = batch_resp.json()["data"]["id"]

    assert client.post(f"/api/v1/finance/payouts/{payout_id}/approve", headers=finance_checker.headers).status_code == 200
    fail_resp = client.post(
        f"/api/v1/finance/payouts/{payout_id}/fail",
        headers=finance_maker.headers,
        json={"failure_reason": "Simulated sandbox B2C timeout"},
    )
    assert fail_resp.status_code == 200, fail_resp.text
    assert fail_resp.json()["data"]["status"] == "failed"

    earnings = list(
        db_session.scalars(
            select(ProfessionalEarning).where(ProfessionalEarning.professional_profile_id == t.profile_id)
        ).all()
    )
    assert len(earnings) == 1 and earnings[0].status == "available"

    # Re-batching the restored available earning succeeds
    re_batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert re_batch.status_code == 201


def test_t1_d_07_refund_reverses_earning_enrolment_and_reconciliation_balances(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T1-D-07: Full refund reverses earning, revokes enrolment, posts reversal GL, and reconciliation balances."""
    t0 = datetime.now(timezone.utc) - timedelta(seconds=5)
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))
    slug = bundle["programme"]["slug"]
    chk = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_actor.headers).json()
    obl_id = UUID(chk["financial_obligation_id"])

    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, obl_id, Decimal("4000.00"))
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    refund_resp = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "4000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Client requested full cancellation within policy window",
        },
    )
    assert refund_resp.status_code == 200, refund_resp.text
    refund_data = refund_resp.json()["data"]
    assert refund_data["status"] == "completed"

    earning = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)
    ).scalar_one()
    assert earning.status == "reversed"

    acc_resp = client.get(f"/api/v1/programmes/{slug}/access", headers=client_actor.headers)
    assert acc_resp.status_code == 200
    assert acc_resp.json()["is_entitled"] is False

    refund_entries = get_ledger_entry_tuples_for_source(db_session, "refund", UUID(refund_data["id"]))
    assert ("4000", "debit", Decimal("400.00")) in refund_entries
    assert ("2000", "debit", Decimal("3600.00")) in refund_entries
    assert ("1000", "credit", Decimal("4000.00")) in refund_entries
    assert all(code != "5100" for code, _, _ in refund_entries)

    t1 = datetime.now(timezone.utc) + timedelta(seconds=5)
    recon_resp = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={
            "period_start": t0.isoformat(),
            "period_end": t1.isoformat(),
            "currency": "KES",
        },
    )
    assert recon_resp.status_code == 200, recon_resp.text
    recon = recon_resp.json()["data"]
    assert Decimal(str(recon["discrepancy"])) == Decimal("0.00")
    assert recon["status"] == "balanced"

    recs_resp = client.get("/api/v1/finance/reconciliation/records", headers=finance_maker.headers)
    assert recs_resp.status_code == 200
    assert any(r["id"] == recon["id"] for r in recs_resp.json()["data"])
