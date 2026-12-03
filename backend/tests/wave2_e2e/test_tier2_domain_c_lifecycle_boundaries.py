"""Tier 2 Domain C: Subscription Lifecycle Boundaries, Renewal & Concurrency (8 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.tests.wave2_e2e.conftest import (
    as_utc,
    build_stk_callback_payload,
    freeze_wave2_clock,
    post_mpesa_callback,
    subscribe_therapist_via_stk,
)
from psychhub_db.models.payments import (
    ProfessionalSubscription,
    Refund,
    SubscriptionEvent,
    SubscriptionPlan,
)


def test_t2_c_01_invalid_state_transitions_rejected(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-C-01: Cancelling expired/cancelled sub fails; historical dates remain unaltered."""
    # 1. Expired subscription cannot be cancelled
    t_exp = therapist_factory(
        sub_status="expired",
        period_start_offset=timedelta(days=-370),
        period_end_offset=timedelta(days=-5),
    )
    orig_start = as_utc(t_exp.subscription.current_period_start)
    orig_end = as_utc(t_exp.subscription.current_period_end)

    r_exp = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t_exp.headers,
        json={"immediate": True, "reason": "Try cancelling expired"},
    )
    assert r_exp.status_code in (400, 404, 409, 422)
    db_session.refresh(t_exp.subscription)
    assert t_exp.subscription.status == "expired"
    assert as_utc(t_exp.subscription.current_period_start) == orig_start
    assert as_utc(t_exp.subscription.current_period_end) == orig_end

    # 2. Already cancelled subscription cannot be cancelled again or activated without valid payment
    t_can = therapist_factory(
        sub_status="cancelled",
        period_start_offset=timedelta(days=-60),
        period_end_offset=timedelta(days=300),
        cancelled_at=datetime.now(timezone.utc) - timedelta(days=10),
    )
    r_can = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t_can.headers,
        json={"immediate": False, "reason": "Double cancel"},
    )
    assert r_can.status_code in (400, 404, 409, 422)

    r_act = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t_can.headers,
        json={"plan_code": "therapist_annual_kes"},
    )
    assert r_act.status_code in (400, 402, 409, 422)
    db_session.refresh(t_can.subscription)
    assert t_can.subscription.status == "cancelled"


def test_t2_c_02_cancel_at_period_end_boundary_expiration_no_grace(
    client,
    db_session: Session,
    therapist_factory,
    monkeypatch,
):
    """T2-C-02: cancel_at_period_end=True at current_period_end == now revokes eligibility with zero grace."""
    now = datetime.now(timezone.utc)
    t = therapist_factory(
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=-365),
        period_end_offset=timedelta(seconds=0),
        cancel_at_period_end=True,
        cancelled_at=now - timedelta(days=30),
    )
    assert t.subscription is not None
    freeze_wave2_clock(monkeypatch, t.subscription.current_period_end)

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"] is None

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403
    dir_resp = client.get("/api/v1/public/professionals", params={"limit": 100})
    assert all(item["id"] != str(t.profile_id) for item in dir_resp.json()["items"])

    db_session.refresh(t.subscription)
    assert t.subscription.status == "expired"


def test_t2_c_03_cancel_missing_or_pending_subscription_rejected(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-C-03: Cancelling when no subscription or only pending exists fails without granting active dates."""
    t_none = therapist_factory(sub_status=None)
    r_none = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t_none.headers,
        json={"immediate": False, "reason": "No sub exists"},
    )
    assert r_none.status_code in (404, 409, 422)

    t_pend = therapist_factory(sub_status="pending")
    r_pend = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t_pend.headers,
        json={"immediate": False, "reason": "Pending only"},
    )
    assert r_pend.status_code in (404, 409, 422)
    db_session.refresh(t_pend.subscription)
    assert t_pend.subscription.status == "pending"


def test_t2_c_04_non_shortening_renewal_preserves_remaining_200_days(
    client,
    therapist_factory,
):
    """T2-C-04: Active sub with 200d remaining extends to T_end + 365d (now + 565d)."""
    t = therapist_factory(
        sub_status="active",
        period_start_offset=timedelta(days=-165),
        period_end_offset=timedelta(days=200),
    )
    t_end = as_utc(t.subscription.current_period_end)

    subscribe_therapist_via_stk(client, t.headers)

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    sub_data = me_resp.json()["data"]
    new_end = as_utc(datetime.fromisoformat(sub_data["current_period_end"]))
    expected_end = t_end + timedelta(days=365)

    assert abs((new_end - expected_end).total_seconds()) < 5
    assert new_end >= datetime.now(timezone.utc) + timedelta(days=564)


def test_t2_c_05_renewal_at_exact_boundary_existing_end_equals_now(
    client,
    therapist_factory,
):
    """T2-C-05: Renewal when existing_end == now yields [now, now + 365 days] with zero lost time."""
    t = therapist_factory(
        sub_status="active",
        period_start_offset=timedelta(days=-365),
        period_end_offset=timedelta(seconds=0),
    )
    now_before = datetime.now(timezone.utc)
    subscribe_therapist_via_stk(client, t.headers)
    now_after = datetime.now(timezone.utc)

    me_resp = client.get("/api/v1/finance/subscriptions/me", headers=t.headers)
    assert me_resp.status_code == 200
    sub = me_resp.json()["data"]
    assert sub is not None and sub["status"] == "active"

    start_dt = as_utc(datetime.fromisoformat(sub["current_period_start"]))
    end_dt = as_utc(datetime.fromisoformat(sub["current_period_end"]))
    assert (end_dt - start_dt).days == 365
    assert end_dt >= now_before + timedelta(days=365) - timedelta(seconds=5)
    assert end_dt <= now_after + timedelta(days=365) + timedelta(seconds=5)


def test_t2_c_06_double_activation_idempotency_and_postgres_unique_active_index(
    client,
    db_session: Session,
    therapist_factory,
    mpesa_webhook_secret,
):
    """T2-C-06: Double checkout/callback idempotency & PG partial unique index uq_prof_sub_one_active."""
    t = therapist_factory(sub_status=None)

    # 1. Double checkout reuses same pending sub & obligation
    c1 = client.post("/api/v1/finance/subscriptions/checkout", headers=t.headers, json={"plan_code": "therapist_annual_kes"}).json()["data"]
    c2 = client.post("/api/v1/finance/subscriptions/checkout", headers=t.headers, json={"plan_code": "therapist_annual_kes"}).json()["data"]
    assert c1["subscription"]["id"] == c2["subscription"]["id"]
    assert c1["obligation_id"] == c2["obligation_id"]

    # 2. Initiate + replay callback twice -> single active subscription
    init_data = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": c1["obligation_id"],
            "provider_code": "mpesa_stk",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    cb = build_stk_callback_payload(
        init_data["checkout_request_id"],
        merchant_request_id=init_data["merchant_request_id"],
        result_code=0,
        amount=Decimal("2000.00"),
    )
    assert post_mpesa_callback(client, cb, secret=mpesa_webhook_secret).status_code == 200
    assert post_mpesa_callback(client, cb, secret=mpesa_webhook_secret).status_code == 200

    active_subs = list(
        db_session.scalars(
            select(ProfessionalSubscription).where(
                ProfessionalSubscription.professional_profile_id == t.profile_id,
                ProfessionalSubscription.status == "active",
            )
        ).all()
    )
    assert len(active_subs) == 1
    alloc_id = active_subs[0].payment_allocation_id
    assert alloc_id is not None

    # 3. Calling /activate again with same already-bound allocation is idempotent / never duplicates active row
    r_act2 = client.post(
        "/api/v1/finance/subscriptions/activate",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(alloc_id)},
    )
    assert r_act2.status_code in (200, 409)

    active_after = list(
        db_session.scalars(
            select(ProfessionalSubscription).where(
                ProfessionalSubscription.professional_profile_id == t.profile_id,
                ProfessionalSubscription.status == "active",
            )
        ).all()
    )
    assert len(active_after) == 1

    # 4. On PostgreSQL, verify uq_prof_sub_one_active via isolated SAVEPOINT
    if db_session.bind.dialect.name == "postgresql":
        plan = db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one()
        now = datetime.now(timezone.utc)
        with pytest.raises(IntegrityError):
            with db_session.begin_nested():
                db_session.add(
                    ProfessionalSubscription(
                        id=uuid.uuid4(),
                        professional_profile_id=t.profile_id,
                        plan_id=plan.id,
                        status="active",
                        current_period_start=now,
                        current_period_end=now + timedelta(days=365),
                    )
                )
                db_session.flush()


def test_t2_c_07_no_unapproved_commercial_policies_or_auto_refunds(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-C-07: No cancellation fee, no auto-refund on cancel, duration strictly 365 days, plan strictly annual KES."""
    t = therapist_factory(sub_status=None)
    chk, _, _, _ = subscribe_therapist_via_stk(client, t.headers)
    assert chk["duration_days"] == 365
    assert Decimal(str(chk["amount_due"])) == Decimal("2000.00")
    assert chk["currency"] == "KES"

    # Attempt cancel with unapproved extra policy fields (ignored or rejected; no refund created)
    cancel_resp = client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t.headers,
        json={
            "immediate": True,
            "reason": "Testing no unapproved refund policy",
            "refund_amount": "1500.00",
            "grace_period_days": 30,
        },
    )
    assert cancel_resp.status_code in (200, 422)
    if cancel_resp.status_code == 200:
        cancel_data = cancel_resp.json()["data"]
        assert cancel_data["status"] == "cancelled"
        assert cancel_data["cancel_at_period_end"] is False
        assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 403

    refunds = list(db_session.scalars(select(Refund)).all())
    assert len(refunds) == 0


def test_t2_c_08_status_date_consistency_and_event_auditability_across_transitions(
    client,
    db_session: Session,
    therapist_factory,
):
    """T2-C-08: Period ordering, status-date consistency, and matching SubscriptionEvent rows hold across lifecycle."""
    t1 = therapist_factory(sub_status=None)
    chk1, _, _, _ = subscribe_therapist_via_stk(client, t1.headers)
    sub1_id = UUID(chk1["subscription"]["id"])
    subscribe_therapist_via_stk(client, t1.headers)
    assert client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t1.headers,
        json={"immediate": False, "reason": "Period end cancel"},
    ).status_code == 200

    sub1 = db_session.get(ProfessionalSubscription, sub1_id)
    assert sub1 is not None
    assert sub1.current_period_end > sub1.current_period_start
    assert sub1.status == "active" and sub1.cancel_at_period_end is True

    events1 = list(
        db_session.scalars(
            select(SubscriptionEvent).where(SubscriptionEvent.subscription_id == sub1_id)
        ).all()
    )
    assert {e.event_type for e in events1} >= {"created_pending", "activated", "renewed", "cancelled"}

    # Immediate cancel checks
    t2 = therapist_factory(sub_status=None)
    chk2, _, _, _ = subscribe_therapist_via_stk(client, t2.headers)
    sub2_id = UUID(chk2["subscription"]["id"])
    assert client.post(
        "/api/v1/finance/subscriptions/cancel",
        headers=t2.headers,
        json={"immediate": True, "reason": "Immediate cancel"},
    ).status_code == 200

    sub2 = db_session.get(ProfessionalSubscription, sub2_id)
    assert sub2 is not None
    assert sub2.status == "cancelled"
    assert sub2.cancelled_at is not None
    assert sub2.current_period_end > sub2.current_period_start
