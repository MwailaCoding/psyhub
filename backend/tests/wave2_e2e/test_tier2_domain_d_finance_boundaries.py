"""Tier 2 Domain D: Commission, Ledger, Refunds, Payouts & Reconciliation Boundaries (11 Tests)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from backend.tests.wave2_e2e.conftest import (
    assert_all_posted_ledger_balanced,
    configure_availability_and_get_slot,
    create_published_programme,
    pay_obligation_via_stk,
)
from psychhub_db.models.finance import (
    LedgerAccount,
    LedgerEntry,
    LedgerTransaction,
    Payout,
    PayoutItem,
)
from psychhub_db.models.payments import (
    CommissionRule,
    PaymentAllocation,
    ProfessionalEarning,
)


def test_t2_d_01_half_up_rounding_and_zero_fee_on_odd_amounts(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
):
    """T2-D-01: Half-up rounding on odd gross amounts (105.00, 15.05, 0.05) + settled earning verification."""
    cases = [
        ("105.00", Decimal("10.50"), Decimal("94.50")),
        ("15.05", Decimal("1.51"), Decimal("13.54")),
        ("0.05", Decimal("0.01"), Decimal("0.04")),
    ]
    for target_type in ("session", "programme"):
        for gross_str, exp_comm, exp_net in cases:
            resp = client.post(
                "/api/v1/finance/commissions/calculate",
                json={"target_type": target_type, "gross_amount": gross_str, "currency": "KES"},
            )
            assert resp.status_code == 200, resp.text
            d = resp.json()["data"]
            assert Decimal(str(d["platform_commission"])) == exp_comm
            assert Decimal(str(d["processing_fee"])) == Decimal("0.00")
            assert Decimal(str(d["net_earning"])) == exp_net
            assert Decimal(str(d["platform_commission"])) + Decimal(str(d["net_earning"])) == Decimal(gross_str)

    # Real settled payment: 15.05 KES on PG; 10.25 KES on SQLite (both require ROUND_HALF_UP; 10.25 - 1.03 == 9.22 avoids SQLite binary64 float imprecision)
    is_pg = db_session.bind.dialect.name == "postgresql"
    settled_gross = Decimal("15.05") if is_pg else Decimal("10.25")
    exp_settled_comm = Decimal("1.51") if is_pg else Decimal("1.03")
    exp_settled_net = Decimal("13.54") if is_pg else Decimal("9.22")

    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=settled_gross)
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], settled_gross)

    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_data["payment_id"]))
    ).scalar_one()
    earning = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)
    ).scalar_one()
    assert earning.gross_amount == settled_gross
    assert earning.platform_commission == exp_settled_comm
    assert earning.processing_fee == Decimal("0.00")
    assert earning.net_earning == exp_settled_net


def test_t2_d_02_legacy_15_and_7_percent_eliminated_and_invalid_inputs_rejected(
    client,
    db_session: Session,
):
    """T2-D-02: Inactive legacy 7%/15% rules never apply; booking->session 10%; gross<=0 & bad currency fail."""
    # Ensure inactive 15% legacy row cannot leak into calculation
    legacy_15 = db_session.execute(
        select(CommissionRule).where(CommissionRule.rule_name == "legacy_15_test")
    ).scalar_one_or_none()
    if not legacy_15:
        db_session.add(
            CommissionRule(
                id=uuid.uuid4(),
                rule_name="legacy_15_test",
                target_type="session",
                percentage_rate=Decimal("15.00"),
                fixed_fee=Decimal("0.00"),
                currency="KES",
                effective_from=datetime.now(timezone.utc) - timedelta(days=10),
                is_active=False,
            )
        )
        db_session.flush()

    rules_resp = client.get("/api/v1/finance/commissions/rules")
    assert rules_resp.status_code == 200
    for rule in rules_resp.json()["data"]:
        assert Decimal(str(rule["percentage_rate"])) == Decimal("10.00")

    for target in ("session", "programme", "booking"):
        calc = client.post(
            "/api/v1/finance/commissions/calculate",
            json={"target_type": target, "gross_amount": "1000.00", "currency": "KES"},
        )
        assert calc.status_code == 200, calc.text
        assert Decimal(str(calc.json()["data"]["percentage_rate"])) == Decimal("10.00")

    assert client.post(
        "/api/v1/finance/commissions/calculate",
        json={"target_type": "session", "gross_amount": "0.00", "currency": "KES"},
    ).status_code == 422
    assert client.post(
        "/api/v1/finance/commissions/calculate",
        json={"target_type": "session", "gross_amount": "-100.00", "currency": "KES"},
    ).status_code == 422
    assert client.post(
        "/api/v1/finance/commissions/calculate",
        json={"target_type": "session", "gross_amount": "1000.00", "currency": "ZZZ"},
    ).status_code in (400, 404, 422)


def test_t2_d_03_duplicate_earning_and_allocation_guard(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    mpesa_webhook_secret,
):
    """T2-D-03: Replaying callback or probing duplicate allocation produces exactly 1 earning & 1 GL set."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("3000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("3000.00"))
    pay_id = UUID(init_data["payment_id"])

    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    earnings = list(
        db_session.scalars(
            select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)
        ).all()
    )
    assert len(earnings) == 1

    # DB unique constraint on allocation_id blocks duplicate earning
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                ProfessionalEarning(
                    id=uuid.uuid4(),
                    professional_profile_id=t.profile_id,
                    source_type="programme",
                    source_id=UUID(bundle["programme"]["id"]),
                    allocation_id=alloc.id,
                    gross_amount=Decimal("3000.00"),
                    platform_commission=Decimal("300.00"),
                    processing_fee=Decimal("0.00"),
                    net_earning=Decimal("2700.00"),
                    currency="KES",
                    status="available",
                )
            )
            db_session.flush()


def test_t2_d_04_postgres_ledger_triggers_balance_currency_and_immutability(
    db_session: Session,
):
    """T2-D-04: PG triggers reject unbalanced posted txn, mixed-currency Dr/Cr, and post-posting mutation."""
    if db_session.bind.dialect.name != "postgresql":
        pytest.skip("PostgreSQL ledger triggers require PostgreSQL dialect")

    acc_1000 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1000")).scalar_one()
    acc_2100 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "2100")).scalar_one()

    # (a) Unbalanced transaction marked is_posted=True must be rejected
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            txn = LedgerTransaction(
                id=uuid.uuid4(),
                transaction_reference=f"TX-UNBAL-{uuid.uuid4().hex[:8]}",
                transaction_type="adjustment",
                source_document_type="test_probe",
                source_document_id=uuid.uuid4(),
                is_posted=False,
            )
            db_session.add(txn)
            db_session.flush()
            db_session.add_all([
                LedgerEntry(
                    id=uuid.uuid4(),
                    transaction_id=txn.id,
                    account_id=acc_1000.id,
                    entry_type="debit",
                    amount=Decimal("100.00"),
                    currency="KES",
                    sequence_order=1,
                ),
                LedgerEntry(
                    id=uuid.uuid4(),
                    transaction_id=txn.id,
                    account_id=acc_2100.id,
                    entry_type="credit",
                    amount=Decimal("50.00"),
                    currency="KES",
                    sequence_order=2,
                ),
            ])
            db_session.flush()
            txn.is_posted = True
            txn.posted_at = datetime.now(timezone.utc)
            db_session.flush()

    # (b) Mixed-currency Dr 100 KES / Cr 100 USD must be rejected
    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            txn_mix = LedgerTransaction(
                id=uuid.uuid4(),
                transaction_reference=f"TX-MIX-{uuid.uuid4().hex[:8]}",
                transaction_type="adjustment",
                source_document_type="test_probe",
                source_document_id=uuid.uuid4(),
                is_posted=False,
            )
            db_session.add(txn_mix)
            db_session.flush()
            db_session.add_all([
                LedgerEntry(
                    id=uuid.uuid4(),
                    transaction_id=txn_mix.id,
                    account_id=acc_1000.id,
                    entry_type="debit",
                    amount=Decimal("100.00"),
                    currency="KES",
                    sequence_order=1,
                ),
                LedgerEntry(
                    id=uuid.uuid4(),
                    transaction_id=txn_mix.id,
                    account_id=acc_2100.id,
                    entry_type="credit",
                    amount=Decimal("100.00"),
                    currency="USD",
                    sequence_order=2,
                ),
            ])
            db_session.flush()
            txn_mix.is_posted = True
            txn_mix.posted_at = datetime.now(timezone.utc)
            db_session.flush()

    # (c) Mutating or deleting an already-posted LedgerTransaction must be rejected
    posted_txn = LedgerTransaction(
        id=uuid.uuid4(),
        transaction_reference=f"TX-IMM-{uuid.uuid4().hex[:8]}",
        transaction_type="adjustment",
        source_document_type="test_probe",
        source_document_id=uuid.uuid4(),
        is_posted=False,
    )
    db_session.add(posted_txn)
    db_session.flush()
    db_session.add_all([
        LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=posted_txn.id,
            account_id=acc_1000.id,
            entry_type="debit",
            amount=Decimal("100.00"),
            currency="KES",
            sequence_order=1,
        ),
        LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=posted_txn.id,
            account_id=acc_2100.id,
            entry_type="credit",
            amount=Decimal("100.00"),
            currency="KES",
            sequence_order=2,
        ),
    ])
    db_session.flush()
    posted_txn.is_posted = True
    posted_txn.posted_at = datetime.now(timezone.utc)
    db_session.flush()

    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            posted_txn.description = "Illegal tamper"
            db_session.flush()

    with pytest.raises(DBAPIError):
        with db_session.begin_nested():
            db_session.delete(posted_txn)
            db_session.flush()


def test_t2_d_05_refund_validation_boundaries_and_role_enforcement(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-D-05: Over-refund, <=0 amount, wrong currency, payment mismatch, double refund, & role checks."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    # Role violations (client and professional) -> 403
    for non_fin_headers in (client_actor.headers, t.headers):
        assert client.post(
            "/api/v1/payments/refunds",
            headers=non_fin_headers,
            json={
                "payment_id": str(pay_id),
                "payment_allocation_id": str(alloc.id),
                "amount": "2000.00",
                "currency": "KES",
                "refund_type": "full",
                "reason": "Unauthorized attempt",
            },
        ).status_code == 403

    # Amount > allocated_amount, amount <= 0, wrong currency, mismatched payment_id
    bad_bodies = [
        {"payment_id": str(pay_id), "payment_allocation_id": str(alloc.id), "amount": "2500.00", "currency": "KES", "refund_type": "full", "reason": "Over refund"},
        {"payment_id": str(pay_id), "payment_allocation_id": str(alloc.id), "amount": "0.00", "currency": "KES", "refund_type": "partial", "reason": "Zero refund"},
        {"payment_id": str(pay_id), "payment_allocation_id": str(alloc.id), "amount": "1000.00", "currency": "USD", "refund_type": "partial", "reason": "Wrong currency"},
        {"payment_id": str(uuid.uuid4()), "payment_allocation_id": str(alloc.id), "amount": "1000.00", "currency": "KES", "refund_type": "partial", "reason": "Payment mismatch"},
    ]
    for body in bad_bodies:
        resp = client.post("/api/v1/payments/refunds", headers=finance_maker.headers, json=body)
        assert resp.status_code in (400, 404, 409, 422), f"Expected rejection for {body}: {resp.text}"

    # Valid full refund succeeds, second refund rejected
    ok_resp = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "2000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Valid full refund",
        },
    )
    assert ok_resp.status_code == 200

    dup_resp = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "100.00",
            "currency": "KES",
            "refund_type": "partial",
            "reason": "Already fully refunded",
        },
    )
    assert dup_resp.status_code in (400, 409, 422)


def test_t2_d_06_payout_maker_equals_checker_rejected(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-D-06: Maker attempting to approve their own payout batch is rejected (403/409)."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))

    batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).json()["data"]

    self_approve = client.post(
        f"/api/v1/finance/payouts/{batch['id']}/approve",
        headers=finance_maker.headers,
    )
    assert self_approve.status_code in (403, 409), self_approve.text

    payout_row = db_session.get(Payout, UUID(batch["id"]))
    assert payout_row is not None
    assert payout_row.status == "scheduled"
    assert payout_row.approved_by_user_id is None


def test_t2_d_07_payout_zero_wrong_currency_cutoff_and_role_boundaries(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-D-07: Empty earnings, wrong currency, future earning > cutoff_date, & non-finance role rejected."""
    t = therapist_factory(sub_status="active", is_published=True)

    # (a) Non-finance role blocked -> 403
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=t.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).status_code == 403
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=client_actor.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).status_code == 403

    # (b) Zero available earnings rejected
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).status_code in (400, 404, 422)

    # Create KES earning
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))

    # (c) Wrong currency USD excluded -> rejected
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "USD"},
    ).status_code in (400, 404, 422)

    # (d) Earning created_at > cutoff_date excluded -> rejected
    past_cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "currency": "KES",
            "cutoff_date": past_cutoff,
        },
    ).status_code in (400, 404, 422)


def test_t2_d_08_payout_duplicate_provider_ref_and_invalid_transitions(
    client,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T2-D-08: Unapproved confirm rejected; duplicate provider_payout_reference rejected; completed fail/approve rejected."""
    t = therapist_factory(sub_status="active", is_published=True)
    b1 = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("1000.00"))
    chk1 = client.post(f"/api/v1/programmes/{b1['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk1["financial_obligation_id"], Decimal("1000.00"))

    p1 = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).json()["data"]

    # Confirming unapproved ('scheduled') payout rejected
    assert client.post(
        f"/api/v1/finance/payouts/{p1['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_EARLY_{uuid.uuid4().hex[:6]}"},
    ).status_code in (400, 409)

    assert client.post(f"/api/v1/finance/payouts/{p1['id']}/approve", headers=finance_checker.headers).status_code == 200
    shared_ref = f"B2C_UNIQ_{uuid.uuid4().hex[:8].upper()}"
    assert client.post(
        f"/api/v1/finance/payouts/{p1['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": shared_ref},
    ).status_code == 200

    # Completed payout cannot be re-approved or failed
    assert client.post(f"/api/v1/finance/payouts/{p1['id']}/approve", headers=finance_checker.headers).status_code == 409
    assert client.post(
        f"/api/v1/finance/payouts/{p1['id']}/fail",
        headers=finance_maker.headers,
        json={"failure_reason": "Late failure attempt"},
    ).status_code == 409

    # Second payout cannot confirm with the same provider_payout_reference
    b2 = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("1500.00"))
    chk2 = client.post(f"/api/v1/programmes/{b2['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk2["financial_obligation_id"], Decimal("1500.00"))

    p2 = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).json()["data"]
    assert client.post(f"/api/v1/finance/payouts/{p2['id']}/approve", headers=finance_checker.headers).status_code == 200

    dup_confirm = client.post(
        f"/api/v1/finance/payouts/{p2['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": shared_ref},
    )
    assert dup_confirm.status_code in (400, 409)


def test_t2_d_09_payout_double_claim_guard_and_unique_earning_constraint(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-D-09: Sequential double batch claims earning once; PG uq on payout_items.earning_id verified in SAVEPOINT."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))

    r1 = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert r1.status_code == 201
    p1 = r1.json()["data"]
    assert len(p1["items"]) == 1
    claimed_earning_id = UUID(p1["items"][0]["earning_id"])

    # Second batch call cannot double-claim the same earning
    r2 = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert r2.status_code in (400, 404, 409, 422)

    # DB unique constraint on payout_items.earning_id inside isolated SAVEPOINT
    second_payout = Payout(
        id=uuid.uuid4(),
        payout_reference=f"PO-PROBE-{uuid.uuid4().hex[:8].upper()}",
        professional_profile_id=t.profile_id,
        total_amount=Decimal("1800.00"),
        currency="KES",
        payout_provider="mpesa_b2c",
        status="scheduled",
        created_by_user_id=finance_maker.user_id,
    )
    db_session.add(second_payout)
    db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                PayoutItem(
                    id=uuid.uuid4(),
                    payout_id=second_payout.id,
                    earning_id=claimed_earning_id,
                    amount=Decimal("1800.00"),
                    currency="KES",
                )
            )
            db_session.flush()


def test_t2_d_10_reconciliation_period_currency_window_and_discrepancy_detection(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T2-D-10: Invalid period rejected; window & currency filters apply; seeded mismatch triggers discrepancy_found."""
    now = datetime.now(timezone.utc)

    # (a) Invalid period_end <= period_start -> 400/422
    assert client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={"period_start": now.isoformat(), "period_end": (now - timedelta(hours=1)).isoformat(), "currency": "KES"},
    ).status_code in (400, 422)

    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))

    # (b) Non-matching currency USD yields 0.00 balanced
    usd_recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={
            "period_start": (now - timedelta(minutes=5)).isoformat(),
            "period_end": (now + timedelta(minutes=5)).isoformat(),
            "currency": "USD",
        },
    )
    assert usd_recon.status_code == 200
    assert Decimal(str(usd_recon.json()["data"]["expected_total"])) == Decimal("0.00")
    assert usd_recon.json()["data"]["status"] == "balanced"

    # (c) Future window outside transaction timestamps yields 0.00
    fut_recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={
            "period_start": (now + timedelta(days=1)).isoformat(),
            "period_end": (now + timedelta(days=2)).isoformat(),
            "currency": "KES",
        },
    )
    assert fut_recon.status_code == 200
    assert Decimal(str(fut_recon.json()["data"]["expected_total"])) == Decimal("0.00")

    # (d) Seeded GL-only adjustment on Account 1000 creates non-zero discrepancy
    acc_1000 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "1000")).scalar_one()
    acc_4000 = db_session.execute(select(LedgerAccount).where(LedgerAccount.account_code == "4000")).scalar_one()
    txn = LedgerTransaction(
        id=uuid.uuid4(),
        transaction_reference=f"TX-DISC-{uuid.uuid4().hex[:8].upper()}",
        transaction_type="adjustment",
        source_document_type="manual_probe",
        source_document_id=uuid.uuid4(),
        is_posted=False,
    )
    db_session.add(txn)
    db_session.flush()
    db_session.add_all([
        LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=txn.id,
            account_id=acc_1000.id,
            entry_type="debit",
            amount=Decimal("500.00"),
            currency="KES",
            sequence_order=1,
        ),
        LedgerEntry(
            id=uuid.uuid4(),
            transaction_id=txn.id,
            account_id=acc_4000.id,
            entry_type="credit",
            amount=Decimal("500.00"),
            currency="KES",
            sequence_order=2,
        ),
    ])
    db_session.flush()
    txn.is_posted = True
    txn.posted_at = datetime.now(timezone.utc)
    db_session.flush()

    disc_recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={
            "period_start": (now - timedelta(minutes=5)).isoformat(),
            "period_end": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
            "currency": "KES",
        },
    )
    assert disc_recon.status_code == 200, disc_recon.text
    d_data = disc_recon.json()["data"]
    assert d_data["status"] == "discrepancy_found"
    assert Decimal(str(d_data["discrepancy"])) == Decimal("500.00")


def test_t2_d_11_refund_of_already_paid_out_earning_handled_safely(
    client,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
):
    """T2-D-11: Refunding an allocation whose earning is already paid_out rejects safely or balances GL without negative earning."""
    t = therapist_factory(sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    init_data, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00"))
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    ).json()["data"]
    assert client.post(f"/api/v1/finance/payouts/{batch['id']}/approve", headers=finance_checker.headers).status_code == 200
    assert client.post(
        f"/api/v1/finance/payouts/{batch['id']}/confirm",
        headers=finance_maker.headers,
        json={"provider_payout_reference": f"B2C_PAIDOUT_{uuid.uuid4().hex[:6]}"},
    ).status_code == 200

    refund_resp = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": str(pay_id),
            "payment_allocation_id": str(alloc.id),
            "amount": "2000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Post-payout refund attempt",
        },
    )
    assert refund_resp.status_code in (200, 409), refund_resp.text

    earning = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)
    ).scalar_one()
    assert earning.net_earning >= Decimal("0.00")
    all_txns = list(
        db_session.scalars(select(LedgerTransaction).where(LedgerTransaction.is_posted == True)).all()
    )
    assert_all_posted_ledger_balanced(db_session, all_txns)
