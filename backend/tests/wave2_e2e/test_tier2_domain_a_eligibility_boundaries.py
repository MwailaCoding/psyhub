"""Tier 2 Domain A: Eligibility Boundaries, Status Matrix & Bypass Prevention (12 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.tests.wave2_e2e.conftest import (
    configure_availability_and_get_slots,
    create_published_programme,
    freeze_wave2_clock,
    pay_obligation_via_stk,
)
from psychhub_db.models.marketplace import Programme
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService


def test_t2_a_01_exact_lower_boundary_period_start_equals_now_permitted(
    client,
    therapist_factory,
    monkeypatch,
):
    """T2-A-01: Active subscription with current_period_start == now (< end) is permitted."""
    t = therapist_factory(
        sub_status="active",
        is_published=False,
        period_start_offset=timedelta(seconds=0),
        period_end_offset=timedelta(days=365),
    )
    assert t.subscription is not None
    freeze_wave2_clock(monkeypatch, t.subscription.current_period_start)

    pub_resp = client.post("/api/v1/professionals/me/profile/publish", headers=t.headers)
    assert pub_resp.status_code == 200, pub_resp.text
    assert pub_resp.json()["is_published"] is True

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert dir_resp.status_code == 200
    assert any(item["id"] == str(t.profile_id) for item in dir_resp.json()["items"])


def test_t2_a_02_exact_upper_boundary_period_end_equals_now_denied(
    client,
    therapist_factory,
    client_actor,
    monkeypatch,
):
    """T2-A-02: Half-open interval [start, end) denies when current_period_end <= now."""
    t = therapist_factory(
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=-365),
        period_end_offset=timedelta(seconds=0),
    )
    assert t.subscription is not None
    frozen_now = freeze_wave2_clock(monkeypatch, t.subscription.current_period_end)

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
    prog_resp = client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={"title": "Boundary Programme", "pricing_type": "free", "price": "0.00"},
    )
    assert prog_resp.status_code == 403

    future_slot = (frozen_now + timedelta(days=3)).replace(minute=0, second=0, microsecond=0).isoformat()
    res_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": future_slot,
        },
    )
    assert res_resp.status_code == 403

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert dir_resp.status_code == 200
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])


def test_t2_a_03_future_dated_subscription_denied(
    client,
    therapist_factory,
    client_actor,
):
    """T2-A-03: Future-dated active subscription (current_period_start > now) is denied everywhere."""
    t = therapist_factory(
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=1),
        period_end_offset=timedelta(days=366),
    )

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
    svc_resp = client.post(
        "/api/v1/professionals/me/services",
        headers=t.headers,
        json={
            "title": "Future Sub Service",
            "description": "Blocked until subscription starts.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "2500.00",
            "currency": "KES",
        },
    )
    assert svc_resp.status_code == 403
    assert client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={"title": "Future Prog", "pricing_type": "free", "price": "0.00"},
    ).status_code == 403

    future_slot = (datetime.now(timezone.utc) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0).isoformat()
    assert client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": future_slot,
        },
    ).status_code == 403

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])


@pytest.mark.parametrize("sub_status", [None, "pending", "expired", "cancelled", "past_due"])
def test_t2_a_04_invalid_subscription_statuses_matrix_denied(
    client,
    therapist_factory,
    client_actor,
    sub_status,
):
    """T2-A-04: Missing, pending, expired, cancelled, and past_due subscriptions fail closed."""
    end_offset = timedelta(days=-5) if sub_status == "expired" else timedelta(days=300)
    start_offset = timedelta(days=-370) if sub_status == "expired" else timedelta(days=-5)
    t = therapist_factory(
        sub_status=sub_status,
        is_published=True,
        period_start_offset=start_offset,
        period_end_offset=end_offset,
    )

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
    assert client.post(
        "/api/v1/professionals/me/services",
        headers=t.headers,
        json={
            "title": "Blocked Service",
            "description": "Should fail without active sub.",
            "service_type": "individual_therapy",
            "duration_minutes": 50,
            "price": "2000.00",
            "currency": "KES",
        },
    ).status_code == 403
    assert client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={"title": "Blocked Prog", "pricing_type": "free", "price": "0.00"},
    ).status_code == 403

    future_slot = (datetime.now(timezone.utc) + timedelta(days=3)).replace(minute=0, second=0, microsecond=0).isoformat()
    assert client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": future_slot,
        },
    ).status_code == 403

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])
    assert client.get(f"/api/v1/public/professionals/{t.profile_id}").status_code == 404


def test_t2_a_05_multiple_subscription_rows_deterministic_selection(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-A-05: 2 historical rows + 0 active -> 403/404; 1 expired + 1 active -> 200 without MultipleResultsFound."""
    t = therapist_factory(
        sub_status="expired",
        is_published=True,
        period_start_offset=timedelta(days=-730),
        period_end_offset=timedelta(days=-365),
    )
    from sqlalchemy import select
    plan = db_session.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
    ).scalar_one()
    now = datetime.now(timezone.utc)

    cancelled_row = ProfessionalSubscription(
        id=uuid.uuid4(),
        professional_profile_id=t.profile_id,
        plan_id=plan.id,
        status="cancelled",
        current_period_start=now - timedelta(days=300),
        current_period_end=now - timedelta(days=100),
        cancelled_at=now - timedelta(days=200),
    )
    db_session.add(cancelled_row)
    db_session.flush()

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
    assert client.get(f"/api/v1/public/professionals/{t.profile_id}").status_code == 404

    active_row = ProfessionalSubscription(
        id=uuid.uuid4(),
        professional_profile_id=t.profile_id,
        plan_id=plan.id,
        status="active",
        current_period_start=now - timedelta(days=1),
        current_period_end=now + timedelta(days=364),
    )
    db_session.add(active_row)
    db_session.flush()

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200
    assert client.get(f"/api/v1/public/professionals/{t.profile_id}").status_code == 200


def test_t2_a_06_profile_update_cannot_bypass_publish_without_subscription(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-A-06: PUT /professionals/me/profile with is_published=True cannot publish unsubscribed profile."""
    t = therapist_factory(sub_status=None, is_published=False)

    resp = client.put(
        "/api/v1/professionals/me/profile",
        headers=t.headers,
        json={"bio": "Trying to bypass publication gate.", "is_published": True},
    )
    assert resp.status_code in (200, 403, 422), resp.text

    profile = db_session.get(ProfessionalProfile, t.profile_id)
    assert profile is not None and profile.is_published is False
    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])


def test_t2_a_07_suspended_user_excluded_and_ambiguous_slug_safe(
    client,
    therapist_factory,
):
    """T2-A-07: Suspended User.account_status excluded; ambiguous partial title lookup never raises 500."""
    suspended_t = therapist_factory(
        sub_status="active",
        is_published=True,
        account_status="suspended",
        title="Dr. Suspended Practitioner",
    )
    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert dir_resp.status_code == 200
    assert all(item["id"] != str(suspended_t.profile_id) for item in dir_resp.json()["items"])
    assert client.get(f"/api/v1/public/professionals/{suspended_t.profile_id}").status_code == 404

    shared_token = f"SharedName_{uuid.uuid4().hex[:6]}"
    t1 = therapist_factory(sub_status="active", is_published=True, title=f"Dr. {shared_token} Alpha")
    t2 = therapist_factory(sub_status="active", is_published=True, title=f"Dr. {shared_token} Beta")

    detail_resp = client.get(f"/api/v1/public/professionals/{shared_token}")
    assert detail_resp.status_code == 200, detail_resp.text
    assert detail_resp.json()["id"] in (str(t1.profile_id), str(t2.profile_id))


def test_t2_a_08_programme_discovery_preview_and_checkout_gated_on_expired_creator(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T2-A-08: When creator subscription expires, published programme is delisted and checkout/enroll blocked."""
    t = therapist_factory(sub_status="active", is_published=True)
    free_b = create_published_programme(client, t.headers, pricing_type="free", price=Decimal("0.00"))
    paid_b = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("4000.00"))

    # Expire creator subscription
    now = datetime.now(timezone.utc)
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(days=1)
    db_session.flush()

    list_resp = client.get("/api/v1/programmes", params={"limit": 100})
    assert list_resp.status_code == 200
    listed_ids = {p["id"] for p in list_resp.json()["items"]}
    assert free_b["programme"]["id"] not in listed_ids
    assert paid_b["programme"]["id"] not in listed_ids

    assert client.get(f"/api/v1/programmes/{paid_b['programme']['slug']}").status_code in (403, 404)
    assert client.get(
        f"/api/v1/programmes/{paid_b['programme']['slug']}/lessons/{paid_b['preview_lesson']['slug']}/preview"
    ).status_code in (403, 404)
    assert client.post(
        f"/api/v1/programmes/{free_b['programme']['slug']}/enroll",
        headers=client_actor.headers,
    ).status_code in (403, 404)
    assert client.post(
        f"/api/v1/programmes/{paid_b['programme']['slug']}/checkout",
        headers=client_actor.headers,
    ).status_code in (403, 404)


def test_t2_a_09_all_bookings_and_availability_endpoints_gated_on_expired_therapist(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T2-A-09: All 10 availability and booking endpoints fail closed (403) when therapist sub expires."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slots = configure_availability_and_get_slots(client, t.profile_id, t.service_id, t.headers, days_ahead=4)

    # Setup bookings in distinct pre-expired states:
    # 1. pending_acceptance (for accept & counter-propose)
    req_accept = client.post(
        "/api/v1/bookings/request",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slots[0]["start_time"],
        },
    ).json()["data"]["id"]

    # 2. counter_proposed (for counter/accept)
    req_counter = client.post(
        "/api/v1/bookings/request",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slots[1]["start_time"],
        },
    ).json()["data"]["id"]
    assert client.post(
        f"/api/v1/bookings/{req_counter}/counter-propose",
        headers=t.headers,
        json={"proposed_start_time": slots[2]["start_time"]},
    ).status_code == 200

    # 3. pending_payment with settled obligation (for /confirm) & confirmed (for /reschedule)
    res_confirm = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slots[3]["start_time"],
        },
    ).json()["data"]["booking_id"]
    # Seed a completed PaymentAllocation for res_confirm while keeping booking.status == 'pending_payment'
    provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.code == "mpesa_c2b")).scalar_one()
    now_setup = datetime.now(timezone.utc)
    obl_conf = FinancialObligation(
        id=uuid.uuid4(),
        debtor_user_id=client_actor.user_id,
        obligation_type="session_payment",
        target_type="session",
        target_id=uuid.UUID(res_confirm),
        amount_due=Decimal("2500.00"),
        amount_paid=Decimal("2500.00"),
        currency="KES",
        status="paid",
        due_date=now_setup + timedelta(hours=2),
    )
    pay_conf = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-CONF-{uuid.uuid4().hex[:8].upper()}",
        provider_id=provider.id,
        payer_user_id=client_actor.user_id,
        obligation_id=obl_conf.id,
        provider_receipt_number=f"RCP{uuid.uuid4().hex[:9].upper()}",
        amount=Decimal("2500.00"),
        currency="KES",
        payment_purpose="session_payment",
        status="completed",
    )
    db_session.add_all([obl_conf, pay_conf])
    db_session.flush()
    db_session.add(
        PaymentAllocation(
            id=uuid.uuid4(),
            payment_id=pay_conf.id,
            obligation_id=obl_conf.id,
            allocated_amount=Decimal("2500.00"),
            currency="KES",
        )
    )
    db_session.flush()

    res_resched = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slots[4]["start_time"],
        },
    ).json()["data"]["booking_id"]
    obl_resched = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": res_resched,
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]["id"]
    pay_obligation_via_stk(client, client_actor.headers, obl_resched, Decimal("2500.00"))

    # Now expire the therapist's subscription!
    now = datetime.now(timezone.utc)
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(minutes=5)
    db_session.flush()

    start_d = (now + timedelta(days=4)).date().isoformat()
    end_d = (now + timedelta(days=6)).date().isoformat()

    assert client.get(f"/api/v1/availability/professionals/{t.profile_id}/services").status_code == 403
    assert client.put(
        f"/api/v1/availability/professionals/{t.profile_id}/rules",
        headers=t.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "timezone": "Africa/Nairobi",
            "buffer_minutes": 10,
            "advance_notice_hours": 1,
            "max_advance_booking_days": 30,
            "weekly_working_hours": [{"day_of_week": 0, "start_time": "09:00", "end_time": "17:00"}],
            "calendar_overrides": [],
        },
    ).status_code == 403
    assert client.get(
        f"/api/v1/availability/professionals/{t.profile_id}/slots",
        params={"service_id": str(t.service_id), "start_date": start_d, "end_date": end_d},
    ).status_code == 403
    assert client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slots[5]["start_time"],
        },
    ).status_code == 403
    assert client.post(
        "/api/v1/bookings/request",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slots[5]["start_time"],
        },
    ).status_code == 403
    assert client.post(f"/api/v1/bookings/{req_accept}/accept", headers=t.headers, json={}).status_code == 403
    assert client.post(
        f"/api/v1/bookings/{req_accept}/counter-propose",
        headers=t.headers,
        json={"proposed_start_time": slots[5]["start_time"]},
    ).status_code == 403
    assert client.post(
        f"/api/v1/bookings/{req_counter}/counter/accept",
        headers=client_actor.headers,
        json={"selected_start_time": slots[2]["start_time"]},
    ).status_code == 403
    assert client.post(
        f"/api/v1/bookings/{res_confirm}/confirm",
        headers=client_actor.headers,
        json={},
    ).status_code == 403
    assert client.post(
        f"/api/v1/bookings/{res_resched}/reschedule",
        headers=client_actor.headers,
        json={"new_start_time": slots[5]["start_time"], "reschedule_reason": "Need another slot"},
    ).status_code == 403


def test_t2_a_10_cross_therapist_service_id_mismatch_rejected(
    client,
    therapist_factory,
    client_actor,
):
    """T2-A-10: Pairing Therapist A's profile_id with Therapist B's service_id is rejected."""
    t_a = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    t_b = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("5000.00"))
    slots_a = configure_availability_and_get_slots(client, t_a.profile_id, t_a.service_id, t_a.headers)

    now = datetime.now(timezone.utc)
    slots_err = client.get(
        f"/api/v1/availability/professionals/{t_a.profile_id}/slots",
        params={
            "service_id": str(t_b.service_id),
            "start_date": (now + timedelta(days=3)).date().isoformat(),
            "end_date": (now + timedelta(days=5)).date().isoformat(),
        },
    )
    assert slots_err.status_code in (400, 404, 422)

    res_err = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t_a.profile_id),
            "service_id": str(t_b.service_id),
            "start_time": slots_a[0]["start_time"],
        },
    )
    assert res_err.status_code in (400, 404, 422)

    req_err = client.post(
        "/api/v1/bookings/request",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t_a.profile_id),
            "service_id": str(t_b.service_id),
            "requested_start_time": slots_a[0]["start_time"],
        },
    )
    assert req_err.status_code in (400, 404, 422)


def test_t2_a_11_moderation_reinstatement_without_active_subscription_blocks_visibility(
    client,
    db_session: Session,
    therapist_factory,
    compliance_actor,
    moderator_actor,
):
    """T2-A-11: Reinstating suspended therapist or programme without active subscription does not restore public visibility."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("3000.00"))
    prog_id = bundle["programme"]["id"]

    # Suspend both practice & programme
    assert client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/suspend",
        headers=compliance_actor.headers,
        json={"reason": "Routine compliance audit review."},
    ).status_code == 200
    assert client.post(
        f"/api/v1/administration/moderation/programmes/{prog_id}/suspend",
        headers=moderator_actor.headers,
        json={"reason": "Content moderation compliance hold."},
    ).status_code == 200

    # Expire therapist subscription while suspended
    now = datetime.now(timezone.utc)
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(hours=1)
    db_session.flush()

    rein_pro = client.post(
        f"/api/v1/administration/professionals/{t.profile_id}/reinstate",
        headers=compliance_actor.headers,
        json={"reason": "Compliance documentation cleared."},
    )
    assert rein_pro.status_code in (200, 403, 409)
    if rein_pro.status_code == 200:
        assert rein_pro.json()["data"]["is_published"] is False

    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])

    rein_prog = client.post(
        "/api/v1/internal/marketplace/moderation/action",
        headers=moderator_actor.headers,
        json={"programme_id": prog_id, "action": "reinstate", "reason": "Moderation cleared"},
    )
    assert rein_prog.status_code == 403


def test_t2_a_12_expired_subscription_blocks_service_and_programme_mutations_and_publish(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-A-12: Missing/expired subscription returns 403 on update_service, update_programme, and publish_programme."""
    t_none = therapist_factory(sub_status=None, is_published=False, service_price=Decimal("2500.00"))
    assert t_none.service_id is not None
    assert (
        client.put(
            f"/api/v1/professionals/me/services/{t_none.service_id}",
            headers=t_none.headers,
            json={"price": "3200.00"},
        ).status_code
        == 403
    )

    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    assert t.service_id is not None

    # Create a ready-to-publish draft programme while subscription is still active
    prog_resp = client.post(
        "/api/v1/author/programmes",
        headers=t.headers,
        json={
            "title": f"Draft Expiry Gate {uuid.uuid4().hex[:6]}",
            "summary": "Structured clinical psychoeducation programme.",
            "description": "Comprehensive evidence-based modules.",
            "pricing_type": "paid",
            "price": "3000.00",
            "currency": "KES",
            "difficulty_level": "all_levels",
        },
    )
    assert prog_resp.status_code == 201, prog_resp.text
    prog_id = prog_resp.json()["id"]

    mod_resp = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules",
        headers=t.headers,
        json={"title": "Module 1", "description": "Core skills", "is_published": True},
    )
    assert mod_resp.status_code == 201, mod_resp.text
    mod_id = mod_resp.json()["id"]

    lesson_resp = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}/lessons",
        headers=t.headers,
        json={
            "title": "Lesson 1 Preview",
            "content_type": "article",
            "body_content": "Preview content.",
            "is_preview": True,
            "is_published": True,
        },
    )
    assert lesson_resp.status_code == 201, lesson_resp.text

    # Expire the therapist's subscription
    now = datetime.now(timezone.utc)
    assert t.subscription is not None
    t.subscription.status = "expired"
    t.subscription.current_period_start = now - timedelta(days=366)
    t.subscription.current_period_end = now - timedelta(minutes=5)
    db_session.flush()

    upd_svc = client.put(
        f"/api/v1/professionals/me/services/{t.service_id}",
        headers=t.headers,
        json={"price": "3200.00"},
    )
    assert upd_svc.status_code == 403, upd_svc.text

    upd_prog = client.put(
        f"/api/v1/author/programmes/{prog_id}",
        headers=t.headers,
        json={"title": "Blocked Programme Title Update"},
    )
    assert upd_prog.status_code == 403, upd_prog.text

    pub_prog = client.post(
        f"/api/v1/author/programmes/{prog_id}/publish",
        headers=t.headers,
        json={"reason": "Attempt publish after subscription expiry"},
    )
    assert pub_prog.status_code == 403, pub_prog.text

    svc_row = db_session.get(ProfessionalService, t.service_id)
    prog_row = db_session.get(Programme, uuid.UUID(prog_id))
    assert svc_row is not None and svc_row.price == Decimal("2500.00")
    assert prog_row is not None and prog_row.publication_status == "draft"
