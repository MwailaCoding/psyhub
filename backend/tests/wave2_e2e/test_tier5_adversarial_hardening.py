"""Tier 5: Independent Adversarial Security & Hardening Suite (T5-01..T5-14 + T5-GAP-01..08)."""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.auth.dependencies import AuthenticatedPrincipal
from backend.app.core.config import clear_settings_cache
from backend.app.core.contracts.auth import AccountStatusEnum
from backend.app.core.exceptions import ConflictError
from backend.app.core.security import generate_session_token, hash_token
from backend.app.factory import create_app
from backend.app.modules.bookings.payment_integration import (
    PaymentFulfilledEvent,
    PaymentIntegrationService,
)
from backend.app.modules.finance.schemas import SubscriptionCheckoutRequest
from backend.app.modules.finance.service import FinanceService
from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from backend.tests.wave2_e2e.conftest import (
    DEFAULT_PASSWORD,
    WAVE2_WEBHOOK_SECRET,
    assert_ledger_balanced_for_source,
    build_stk_callback_payload,
    configure_availability_and_get_slot,
    configure_availability_and_get_slots,
    create_published_programme,
    freeze_wave2_clock,
    get_ledger_entry_tuples_for_source,
    onboard_therapist_via_api,
    pay_obligation_via_stk,
    post_mpesa_callback,
    subscribe_therapist_via_stk,
)
from psychhub_db.core.base import Base
from psychhub_db.models.administration import ModerationCase
from psychhub_db.models.bookings import Booking, SessionModel, SlotReservation
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.finance import LedgerAccount, LedgerTransaction
from psychhub_db.models.identity import AuthSession, Role, User, UserRole
from psychhub_db.models.marketplace import Enrolment, Programme
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionEvent,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalApplication,
    ProfessionalAuthorization,
    ProfessionalProfile,
)


def _create_raw_user_session(
    db_session: Session,
    *,
    prefix: str,
    roles: List[str],
    account_status: str = "active",
    email_verified: bool = True,
) -> tuple[User, Dict[str, str]]:
    """Create a user + AuthSession directly in db_session (supports pending_verification/suspended/deactivated)."""
    user = User(
        id=uuid.uuid4(),
        email=f"t5_{prefix}_{uuid.uuid4().hex[:10]}@psychhub.ke",
        password_hash="hashed_pw_t5",
        account_status=account_status,
        email_verified=email_verified,
    )
    db_session.add(user)
    db_session.flush()

    for role_name in roles:
        role_obj = IdentityService._ensure_role(db_session, role_name)
        db_session.add(UserRole(user_id=user.id, role_id=role_obj.id))

    raw_token, token_hash = generate_session_token()
    now = datetime.now(timezone.utc)
    sess = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        session_token_hash=token_hash,
        ip_address="127.0.0.1",
        user_agent="Tier5AdversarialClient",
        is_revoked=False,
        expires_at=now + timedelta(hours=24),
        created_at=now,
    )
    db_session.add(sess)
    db_session.flush()
    return user, {"Authorization": f"Bearer {raw_token}"}


# =============================================================================
# T5-01: Unverified (pending_verification) & Inactive (suspended/deactivated) Caller Matrix
# =============================================================================


def test_t5_01_unverified_and_inactive_caller_matrix(
    client: TestClient,
    db_session: Session,
    therapist_factory,
):
    """T5-01: pending_verification, suspended, and deactivated callers are blocked (403) on all commercial/booking/avatar routes."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)
    free_prog = create_published_programme(client, t.headers, pricing_type="free", price=Decimal("0.00"))
    paid_prog = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("3000.00"))

    pending_u, pending_hdr = _create_raw_user_session(
        db_session,
        prefix="pending",
        roles=["client", "professional"],
        account_status="pending_verification",
        email_verified=False,
    )
    susp_u, susp_hdr = _create_raw_user_session(
        db_session,
        prefix="susp",
        roles=["client", "professional"],
        account_status="suspended",
        email_verified=True,
    )
    deact_u, deact_hdr = _create_raw_user_session(
        db_session,
        prefix="deact",
        roles=["client", "professional"],
        account_status="deactivated",
        email_verified=True,
    )

    for label, hdr in (
        ("pending_verification", pending_hdr),
        ("suspended", susp_hdr),
        ("deactivated", deact_hdr),
    ):
        assert (
            client.post(
                "/api/v1/bookings/reserve",
                headers=hdr,
                json={
                    "professional_profile_id": str(t.profile_id),
                    "service_id": str(t.service_id),
                    "start_time": slot_start,
                },
            ).status_code
            == 403
        ), f"{label} bypassed /bookings/reserve"
        assert (
            client.post(
                "/api/v1/bookings/request",
                headers=hdr,
                json={
                    "professional_profile_id": str(t.profile_id),
                    "service_id": str(t.service_id),
                    "start_time": slot_start,
                },
            ).status_code
            == 403
        ), f"{label} bypassed /bookings/request"
        assert client.get("/api/v1/bookings", headers=hdr).status_code == 403
        assert (
            client.post(
                "/api/v1/professionals/me/profile/avatar/presigned-upload",
                headers=hdr,
                json={
                    "file_name": "avatar.jpg",
                    "mime_type": "image/jpeg",
                    "file_size_bytes": 1024,
                },
            ).status_code
            == 403
        ), f"{label} bypassed /avatar/presigned-upload"
        assert (
            client.post(
                f"/api/v1/programmes/{free_prog['programme']['slug']}/enroll",
                headers=hdr,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/programmes/{paid_prog['programme']['slug']}/checkout",
                headers=hdr,
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/payments/obligations",
                headers=hdr,
                json={
                    "obligation_type": "programme_purchase",
                    "target_type": "programme",
                    "target_id": paid_prog["programme"]["id"],
                    "amount_due": "3000.00",
                    "currency": "KES",
                    "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/payments/initiate",
                headers=hdr,
                json={
                    "obligation_id": str(uuid.uuid4()),
                    "provider_code": "mpesa_c2b",
                    "phone_number": "0712345678",
                    "amount": "3000.00",
                    "currency": "KES",
                },
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/finance/subscriptions/checkout",
                headers=hdr,
                json={"plan_code": "therapist_annual_kes"},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/professionals/me/profile", headers=hdr).status_code == 403
        assert client.get("/api/v1/engagements/relationships", headers=hdr).status_code == 403

    # V3 defense-in-depth: even if a user already owns a provisioned SessionModel and is
    # subsequently downgraded to pending_verification, POST /sessions/{id}/join-token -> 403.
    downgraded_u, downgraded_hdr = _create_raw_user_session(
        db_session,
        prefix="downgraded_sess",
        roles=["client"],
        account_status="active",
        email_verified=True,
    )
    own_slot_start = configure_availability_and_get_slot(
        client, t.profile_id, t.service_id, t.headers, days_ahead=5
    )
    own_res = client.post(
        "/api/v1/bookings/reserve",
        headers=downgraded_hdr,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": own_slot_start,
        },
    )
    assert own_res.status_code == 201, own_res.text
    own_bk_id = UUID(own_res.json()["data"]["booking_id"])
    own_ob_resp = client.post(
        "/api/v1/payments/obligations",
        headers=downgraded_hdr,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": str(own_bk_id),
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    )
    assert own_ob_resp.status_code == 201, own_ob_resp.text
    pay_obligation_via_stk(client, downgraded_hdr, own_ob_resp.json()["data"]["id"], Decimal("2500.00"))
    own_sess = db_session.execute(
        select(SessionModel).where(SessionModel.booking_id == own_bk_id)
    ).scalar_one()

    downgraded_u.account_status = "pending_verification"
    downgraded_u.email_verified = False
    db_session.commit()

    assert (
        client.post(f"/api/v1/sessions/{own_sess.id}/join-token", headers=downgraded_hdr).status_code
        == 403
    )
    assert client.get(f"/api/v1/sessions/{own_sess.id}", headers=downgraded_hdr).status_code == 403
    assert client.get("/api/v1/engagements/relationships", headers=downgraded_hdr).status_code == 403

    # Zero Booking or SlotReservation rows created for pending_verification/suspended/deactivated
    blocked_ids = [pending_u.id, susp_u.id, deact_u.id]
    assert (
        db_session.scalar(
            select(func.count(Booking.id)).where(Booking.client_user_id.in_(blocked_ids))
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(SlotReservation.id)).where(
                SlotReservation.client_user_id.in_(blocked_ids)
            )
        )
        == 0
    )


# =============================================================================
# T5-02: Granular RBAC & platform_admin Air-Gap Matrix (+ F3 financial_controller)
# =============================================================================


def test_t5_02_rbac_and_platform_admin_air_gap_matrix(
    client: TestClient,
    db_session: Session,
    wave2_user_factory,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T5-02: Enforces platform_admin air-gap across clinical/compliance/finance/booking bypasses and unlocks financial_controller."""
    t = therapist_factory(sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    # Create relationship, booking, compliance application, earning, and paid programme allocation
    rel = ClientProfessionalRelationship(
        id=uuid.uuid4(),
        client_user_id=client_actor.user_id,
        professional_profile_id=t.profile_id,
        status="active",
        established_at=datetime.now(timezone.utc),
    )
    db_session.add(rel)

    booking_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    )
    assert booking_resp.status_code == 201
    booking_id = booking_resp.json()["data"]["booking_id"]

    applicant = wave2_user_factory(prefix="t5_app", roles=["client"])
    cat = ProfessionalServiceManager.ensure_default_category(db_session)
    app_row = ProfessionalApplication(
        id=uuid.uuid4(),
        user_id=applicant.user_id,
        category_id=cat.id,
        personal_statement="Licensed psychotherapist applying for verification.",
        years_of_experience=5,
        status="under_review",
        submitted_at=datetime.now(timezone.utc),
    )
    db_session.add(app_row)

    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    chk = client.post(
        f"/api/v1/programmes/{bundle['programme']['slug']}/checkout",
        headers=client_actor.headers,
    ).json()
    init_data, _, _ = pay_obligation_via_stk(
        client, client_actor.headers, chk["financial_obligation_id"], Decimal("2000.00")
    )
    pay_id = UUID(init_data["payment_id"])
    alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == pay_id)
    ).scalar_one()

    support_actor = wave2_user_factory(prefix="t5_sup", roles=["support_agent"])
    mod_actor = wave2_user_factory(prefix="t5_mod", roles=["moderator"])
    comp_actor = wave2_user_factory(prefix="t5_comp", roles=["compliance_officer"])
    fc_actor = wave2_user_factory(prefix="t5_fc", roles=["financial_controller"])
    padmin_actor = wave2_user_factory(prefix="t5_pa", roles=["platform_admin"])

    non_safeguarding = (
        client_actor.headers,
        t.headers,
        support_actor.headers,
        mod_actor.headers,
        comp_actor.headers,
        fc_actor.headers,
        finance_maker.headers,
        padmin_actor.headers,
    )
    for hdr in non_safeguarding:
        assert client.get("/api/v1/safeguarding/cases", headers=hdr).status_code == 403

    # Unauthenticated checks
    assert client.get("/api/v1/safeguarding/cases").status_code == 401
    assert client.get(f"/api/v1/engagements/relationships/{rel.id}").status_code == 401
    assert client.post(f"/api/v1/compliance/applications/{app_row.id}/approve").status_code == 401
    assert client.get("/api/v1/finance/ledger/transactions").status_code == 401
    assert client.get("/api/v1/finance/reconciliation/records").status_code == 401

    # Clinical engagement relationship access: platform_admin strictly 403; participant 200
    for hdr in (padmin_actor.headers, fc_actor.headers, comp_actor.headers, support_actor.headers, mod_actor.headers):
        assert client.get(f"/api/v1/engagements/relationships/{rel.id}", headers=hdr).status_code == 403
    assert client.get(f"/api/v1/engagements/relationships/{rel.id}", headers=client_actor.headers).status_code == 200

    # Compliance approval: platform_admin & financial_controller strictly 403; compliance_officer 200
    for hdr in (padmin_actor.headers, fc_actor.headers, finance_maker.headers, mod_actor.headers, support_actor.headers, t.headers, client_actor.headers):
        assert client.post(f"/api/v1/compliance/applications/{app_row.id}/approve", headers=hdr).status_code == 403
    assert client.post(f"/api/v1/compliance/applications/{app_row.id}/approve", headers=comp_actor.headers).status_code == 200

    # Finance Ledger, Recon & Payouts: platform_admin & non-finance strictly 403; financial_controller & finance_manager 200/201
    for hdr in (padmin_actor.headers, comp_actor.headers, mod_actor.headers, support_actor.headers, t.headers, client_actor.headers):
        assert client.get("/api/v1/finance/ledger/accounts", headers=hdr).status_code == 403
        assert client.get("/api/v1/finance/ledger/transactions", headers=hdr).status_code == 403
        assert client.get("/api/v1/finance/reconciliation/records", headers=hdr).status_code == 403
        assert (
            client.post(
                "/api/v1/finance/payouts/batches",
                headers=hdr,
                json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/payments/refunds",
                headers=hdr,
                json={
                    "payment_id": str(pay_id),
                    "payment_allocation_id": str(alloc.id),
                    "amount": "2000.00",
                    "currency": "KES",
                    "refund_type": "full",
                    "reason": "Unauthorized refund attempt",
                },
            ).status_code
            == 403
        )

    assert client.get("/api/v1/finance/ledger/accounts", headers=fc_actor.headers).status_code == 200
    assert client.get("/api/v1/finance/ledger/transactions", headers=fc_actor.headers).status_code == 200
    assert client.get("/api/v1/finance/reconciliation/records", headers=fc_actor.headers).status_code == 200

    # financial_controller can create payout batch (Maker) and finance_manager can approve (Checker)
    batch_resp = client.post(
        "/api/v1/finance/payouts/batches",
        headers=fc_actor.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert batch_resp.status_code == 201, batch_resp.text
    payout_id = batch_resp.json()["data"]["id"]
    assert client.post(f"/api/v1/finance/payouts/{payout_id}/approve", headers=finance_maker.headers).status_code == 200

    # Unpaid booking confirm & availability mutation & V1 booking/availability/internal-marketplace escalation: platform_admin blocked
    assert client.post(f"/api/v1/bookings/{booking_id}/confirm", headers=padmin_actor.headers, json={}).status_code == 403
    assert client.get(f"/api/v1/bookings/{booking_id}", headers=padmin_actor.headers).status_code == 403
    assert client.get(f"/api/v1/availability/professionals/{t.profile_id}/rules", headers=padmin_actor.headers).status_code == 403
    pa_list_bk = client.get("/api/v1/bookings", headers=padmin_actor.headers)
    assert pa_list_bk.status_code == 200, pa_list_bk.text
    assert pa_list_bk.json()["items"] == []
    assert pa_list_bk.json()["pagination"]["total_items"] == 0
    assert (
        client.put(
            f"/api/v1/availability/professionals/{t.profile_id}/rules",
            headers=padmin_actor.headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "timezone": "Africa/Nairobi",
                "buffer_minutes": 10,
                "advance_notice_hours": 1,
                "max_advance_booking_days": 30,
                "weekly_working_hours": [{"day_of_week": 1, "start_time": "09:00", "end_time": "17:00"}],
                "calendar_overrides": [],
            },
        ).status_code
        == 403
    )

    # V1: platform_admin cannot forge internal marketplace payment-allocated or payment-refunded events
    pa_alloc_evt = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=padmin_actor.headers,
        json={
            "payment_allocation_id": str(alloc.id),
            "financial_obligation_id": str(alloc.obligation_id),
            "payer_user_id": str(client_actor.user_id),
            "target_entity_id": bundle["programme"]["id"],
            "programme_id": bundle["programme"]["id"],
            "allocated_amount": "2000.00",
            "currency": "KES",
        },
    )
    assert pa_alloc_evt.status_code == 403
    pa_ref_evt = client.post(
        "/api/v1/internal/marketplace/events/payment-refunded",
        headers=padmin_actor.headers,
        json={
            "payment_allocation_id": str(alloc.id),
            "reason": "Unauthorized platform_admin enrolment revocation",
        },
    )
    assert pa_ref_evt.status_code == 403
    active_enr = db_session.execute(
        select(Enrolment).where(
            Enrolment.user_id == client_actor.user_id,
            Enrolment.programme_id == UUID(bundle["programme"]["id"]),
        )
    ).scalar_one()
    db_session.refresh(active_enr)
    assert active_enr.status == "active"

    # financial_controller can issue refund (when earning isn't paid out; create a fresh paid programme)
    bundle2 = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("1000.00"))
    chk2 = client.post(f"/api/v1/programmes/{bundle2['programme']['slug']}/checkout", headers=client_actor.headers).json()
    init2, _, _ = pay_obligation_via_stk(client, client_actor.headers, chk2["financial_obligation_id"], Decimal("1000.00"))
    alloc2 = db_session.execute(select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init2["payment_id"]))).scalar_one()
    ref_resp = client.post(
        "/api/v1/payments/refunds",
        headers=fc_actor.headers,
        json={
            "payment_id": init2["payment_id"],
            "payment_allocation_id": str(alloc2.id),
            "amount": "1000.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Controller authorized refund",
        },
    )
    assert ref_resp.status_code == 200, ref_resp.text

    # Subscription checkout: non-professional roles blocked (403); professional allowed (201)
    for hdr in (padmin_actor.headers, fc_actor.headers, finance_maker.headers, comp_actor.headers, client_actor.headers):
        assert (
            client.post(
                "/api/v1/finance/subscriptions/checkout",
                headers=hdr,
                json={"plan_code": "therapist_annual_kes"},
            ).status_code
            == 403
        )
    assert (
        client.post(
            "/api/v1/finance/subscriptions/checkout",
            headers=t.headers,
            json={"plan_code": "therapist_annual_kes"},
        ).status_code
        == 201
    )


# =============================================================================
# T5-03: Spoofed X-Test-User-Id / X-Test-Roles Header Rejection
# =============================================================================


def test_t5_03_spoofed_test_headers_rejected(client: TestClient):
    """T5-03: Unauthenticated requests carrying X-Test-User-Id / X-Test-Roles headers must return 401."""
    spoof_headers = {
        "X-Test-User-Id": str(uuid.uuid4()),
        "X-Test-Roles": "super_admin,platform_admin,finance_manager,financial_controller",
        "X-Test-Account-Status": "active",
    }
    for method, path in (
        ("GET", "/api/v1/finance/ledger/accounts"),
        ("GET", "/api/v1/professionals/me/profile"),
        ("GET", "/api/v1/bookings"),
        ("POST", "/api/v1/payments/refunds"),
    ):
        resp = client.request(method, path, headers=spoof_headers)
        assert resp.status_code == 401, f"Spoofed headers accepted on {method} {path}: {resp.status_code}"


# =============================================================================
# T5-04: Cross-Therapist IDOR Gauntlet (Authoring, Services, Availability)
# =============================================================================


def test_t5_04_cross_therapist_authoring_services_availability_idor(
    client: TestClient,
    therapist_factory,
):
    """T5-04: Therapist B cannot view/mutate Therapist A's services, availability rules, or programmes."""
    ta = therapist_factory(prefix="ta_idor", sub_status="active", is_published=True)
    tb = therapist_factory(prefix="tb_idor", sub_status="active", is_published=True)
    bundle = create_published_programme(client, ta.headers, pricing_type="free")
    prog_id = bundle["programme"]["id"]
    mod_id = bundle["module"]["id"]

    # Services IDOR
    assert (
        client.put(
            f"/api/v1/professionals/me/services/{ta.service_id}",
            headers=tb.headers,
            json={"title": "Hijacked Service", "price": "100.00"},
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/professionals/me/services/{ta.service_id}", headers=tb.headers).status_code == 403

    # Availability IDOR
    assert client.get(f"/api/v1/availability/professionals/{ta.profile_id}/rules", headers=tb.headers).status_code == 403
    assert (
        client.put(
            f"/api/v1/availability/professionals/{ta.profile_id}/rules",
            headers=tb.headers,
            json={
                "professional_profile_id": str(ta.profile_id),
                "timezone": "Africa/Nairobi",
                "buffer_minutes": 10,
                "advance_notice_hours": 1,
                "max_advance_booking_days": 30,
                "weekly_working_hours": [{"day_of_week": 1, "start_time": "09:00", "end_time": "17:00"}],
                "calendar_overrides": [],
            },
        ).status_code
        == 403
    )

    # Programme authoring IDOR
    assert client.get(f"/api/v1/author/programmes/{prog_id}", headers=tb.headers).status_code == 403
    assert (
        client.put(
            f"/api/v1/author/programmes/{prog_id}",
            headers=tb.headers,
            json={"title": "Hijacked Programme"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/author/programmes/{prog_id}",
            headers=tb.headers,
            json={"pricing_type": "paid", "price": "999.00", "currency": "KES"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/author/programmes/{prog_id}/modules",
            headers=tb.headers,
            json={"title": "Rogue Module"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}",
            headers=tb.headers,
            json={"title": "Hijacked Module"},
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/author/programmes/{prog_id}/publish", headers=tb.headers, json={}).status_code == 403
    assert client.post(f"/api/v1/author/programmes/{prog_id}/unpublish", headers=tb.headers, json={}).status_code == 403
    assert client.post(f"/api/v1/author/programmes/{prog_id}/archive", headers=tb.headers, json={}).status_code == 403
    assert client.delete(f"/api/v1/author/programmes/{prog_id}", headers=tb.headers).status_code == 403


# =============================================================================
# T5-05: Cross-User IDOR Gauntlet (Bookings, Obligations, Payments, Learner)
# =============================================================================


def test_t5_05_cross_user_booking_payment_learner_idor(
    client: TestClient,
    wave2_user_factory,
    therapist_factory,
):
    """T5-05: Enforces cross-client, cross-learner, client-vs-therapist, and cross-therapist IDOR boundaries."""
    ta = therapist_factory(prefix="t5_ta", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    tb = therapist_factory(prefix="t5_tb", sub_status="active", is_published=True)
    client_a = wave2_user_factory(prefix="t5_ca", roles=["client", "learner"])
    client_b = wave2_user_factory(prefix="t5_cb", roles=["client", "learner"])

    slot_start = configure_availability_and_get_slot(client, ta.profile_id, ta.service_id, ta.headers, days_ahead=4)
    res_a = client.post(
        "/api/v1/bookings/reserve",
        headers=client_a.headers,
        json={
            "professional_profile_id": str(ta.profile_id),
            "service_id": str(ta.service_id),
            "start_time": slot_start,
        },
    )
    assert res_a.status_code == 201
    booking_id = res_a.json()["data"]["booking_id"]

    req_start = (datetime.now(timezone.utc) + timedelta(days=6, hours=10)).isoformat()
    req_a = client.post(
        "/api/v1/bookings/request",
        headers=client_a.headers,
        json={
            "professional_profile_id": str(ta.profile_id),
            "service_id": str(ta.service_id),
            "requested_start_time": req_start,
        },
    )
    assert req_a.status_code == 201
    req_booking_id = req_a.json()["data"]["id"]

    # Client B cannot read/cancel/reschedule/confirm Client A's booking
    assert client.get(f"/api/v1/bookings/{booking_id}", headers=client_b.headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/bookings/{booking_id}/cancel",
            headers=client_b.headers,
            json={"cancellation_reason": "Malicious cross-client cancellation"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/bookings/{booking_id}/reschedule",
            headers=client_b.headers,
            json={
                "new_start_time": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
                "reschedule_reason": "Malicious cross-client reschedule",
            },
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/bookings/{booking_id}/confirm", headers=client_b.headers, json={}).status_code == 403

    # Client A cannot perform therapist actions on own booking; Therapist B cannot act on Therapist A's booking
    for bad_hdr in (client_a.headers, tb.headers):
        assert client.post(f"/api/v1/bookings/{req_booking_id}/accept", headers=bad_hdr, json={}).status_code == 403
        assert (
            client.post(
                f"/api/v1/bookings/{req_booking_id}/reject",
                headers=bad_hdr,
                json={"rejection_reason": "Unauthorized rejection attempt"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/bookings/{req_booking_id}/counter-propose",
                headers=bad_hdr,
                json={"proposed_start_time": (datetime.now(timezone.utc) + timedelta(days=8)).isoformat()},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/bookings/{booking_id}/attendance",
                headers=bad_hdr,
                json={"attendance_status": "attended"},
            ).status_code
            == 403
        )

    # Paid programme enrolment + obligation/payment IDOR
    bundle = create_published_programme(client, ta.headers, pricing_type="paid", price=Decimal("2000.00"))
    slug = bundle["programme"]["slug"]
    chk = client.post(f"/api/v1/programmes/{slug}/checkout", headers=client_a.headers).json()
    ob_id = chk["financial_obligation_id"]
    init_data, _, _ = pay_obligation_via_stk(client, client_a.headers, ob_id, Decimal("2000.00"))
    pay_id = init_data["payment_id"]

    assert client.get(f"/api/v1/payments/obligations/{ob_id}", headers=client_b.headers).status_code == 403
    assert client.get(f"/api/v1/payments/{pay_id}/status", headers=client_b.headers).status_code == 403
    assert client.get(f"/api/v1/payments/{pay_id}", headers=client_b.headers).status_code == 403
    assert client.get(f"/api/v1/learner/programmes/{slug}", headers=client_b.headers).status_code == 403


# =============================================================================
# T5-06: Client /professionals/me/profile & Dual-Role GET /bookings Visibility
# =============================================================================


def test_t5_06_client_profile_creation_and_dual_role_booking_visibility(
    client: TestClient,
    therapist_factory,
    client_actor,
):
    """T5-06 (F5): Calling GET /professionals/me/profile or holding dual roles never hides client bookings in GET /bookings."""
    ta = therapist_factory(prefix="t5_06_a", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    tb = therapist_factory(prefix="t5_06_b", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_a = configure_availability_and_get_slot(client, ta.profile_id, ta.service_id, ta.headers, days_ahead=3)
    slot_b = configure_availability_and_get_slot(client, tb.profile_id, tb.service_id, tb.headers, days_ahead=4)

    # 1. Client books with Therapist A -> visible before and after GET /professionals/me/profile
    res_c = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(ta.profile_id),
            "service_id": str(ta.service_id),
            "start_time": slot_a,
        },
    )
    assert res_c.status_code == 201
    booking_c_id = res_c.json()["data"]["booking_id"]

    assert client.get("/api/v1/professionals/me/profile", headers=client_actor.headers).status_code == 200
    list_c = client.get("/api/v1/bookings", headers=client_actor.headers)
    assert list_c.status_code == 200
    assert any(item["id"] == booking_c_id for item in list_c.json()["items"])

    # 2. Dual-role Therapist A books as a client with Therapist B -> sees BOTH incoming and outgoing bookings
    res_ta = client.post(
        "/api/v1/bookings/reserve",
        headers=ta.headers,
        json={
            "professional_profile_id": str(tb.profile_id),
            "service_id": str(tb.service_id),
            "start_time": slot_b,
        },
    )
    assert res_ta.status_code == 201
    booking_ta_id = res_ta.json()["data"]["booking_id"]

    list_ta = client.get("/api/v1/bookings", headers=ta.headers)
    assert list_ta.status_code == 200
    ids_ta = {item["id"] for item in list_ta.json()["items"]}
    assert booking_c_id in ids_ta
    assert booking_ta_id in ids_ta


# =============================================================================
# T5-07: Service Deactivation vs Update Bypass & Mass-Assignment
# =============================================================================


def test_t5_07_service_deactivation_vs_update_and_mass_assignment(
    client: TestClient,
    db_session: Session,
    therapist_factory,
):
    """T5-07: Expired sub permits pure deactivation {is_active: false} but rejects price/title edits; PUT /me/profile rejects extra fields."""
    t = therapist_factory(
        prefix="t5_07",
        sub_status="expired",
        period_start_offset=timedelta(days=-370),
        period_end_offset=timedelta(days=-5),
        is_published=False,
    )

    assert (
        client.put(
            f"/api/v1/professionals/me/services/{t.service_id}",
            headers=t.headers,
            json={"is_active": False, "price": "100.00"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/professionals/me/services/{t.service_id}",
            headers=t.headers,
            json={"is_active": False, "title": "Bypass Title"},
        ).status_code
        == 403
    )
    deact_resp = client.put(
        f"/api/v1/professionals/me/services/{t.service_id}",
        headers=t.headers,
        json={"is_active": False},
    )
    assert deact_resp.status_code == 200
    assert deact_resp.json()["is_active"] is False

    # Mass-assignment on PUT /me/profile
    assert (
        client.put(
            "/api/v1/professionals/me/profile",
            headers=t.headers,
            json={"is_published": True},
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/api/v1/professionals/me/profile",
            headers=t.headers,
            json={"user_id": str(uuid.uuid4())},
        ).status_code
        == 422
    )
    db_session.refresh(t.profile)
    assert t.profile.is_published is False


# =============================================================================
# T5-08: cancel_at_period_end=True Pre-Expiry vs Post-Expiry Across All Modules
# =============================================================================


def test_t5_08_cancel_at_period_end_pre_vs_post_expiry_all_modules(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    client_actor,
    monkeypatch,
):
    """T5-08: While cancel_at_period_end=True and now < period_end all 4 surfaces work; at now >= period_end all 4 fail."""
    t = therapist_factory(
        prefix="t5_08",
        sub_status="active",
        is_published=True,
        period_start_offset=timedelta(days=-360),
        period_end_offset=timedelta(days=5),
        service_price=Decimal("2500.00"),
    )
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers, days_ahead=2)
    assert (
        client.post(
            "/api/v1/finance/subscriptions/cancel",
            headers=t.headers,
            json={"immediate": False, "reason": "Scheduled end of term"},
        ).status_code
        == 200
    )

    # Pre-expiry: directory, bookings, authoring, service update all succeed
    assert any(
        item["id"] == str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert (
        client.post(
            "/api/v1/bookings/reserve",
            headers=client_actor.headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "service_id": str(t.service_id),
                "start_time": slot_start,
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/author/programmes",
            headers=t.headers,
            json={"title": "Pre-Expiry Scheduled Cancel Prog", "pricing_type": "free", "price": "0.00"},
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/v1/professionals/me/services/{t.service_id}",
            headers=t.headers,
            json={"title": "Updated Before Period End"},
        ).status_code
        == 200
    )

    # Freeze clock past period_end
    db_session.refresh(t.subscription)
    freeze_wave2_clock(monkeypatch, t.subscription.current_period_end + timedelta(seconds=1))
    slot_start_2 = (t.subscription.current_period_end + timedelta(days=2)).replace(
        hour=10, minute=0, second=0, microsecond=0
    ).isoformat()

    assert all(
        item["id"] != str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert (
        client.post(
            "/api/v1/bookings/reserve",
            headers=client_actor.headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "service_id": str(t.service_id),
                "start_time": slot_start_2,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/author/programmes",
            headers=t.headers,
            json={"title": "Post-Expiry Blocked Prog", "pricing_type": "free", "price": "0.00"},
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/professionals/me/services/{t.service_id}",
            headers=t.headers,
            json={"title": "Blocked After Period End"},
        ).status_code
        == 403
    )


# =============================================================================
# T5-09: Enrolled Learner Continuity When Creator Subscription Expires/Cancels
# =============================================================================


def test_t5_09_enrolled_learner_continuity_after_creator_sub_expires_or_cancels(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    wave2_user_factory,
):
    """T5-09: Existing free/paid learners retain syllabus/heartbeat/complete access while public discovery/new enrolment is blocked."""
    t = therapist_factory(prefix="t5_09", sub_status="active", is_published=True)
    free_b = create_published_programme(client, t.headers, pricing_type="free", price=Decimal("0.00"))
    paid_b = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2500.00"))
    free_slug = free_b["programme"]["slug"]
    paid_slug = paid_b["programme"]["slug"]
    free_les_slug = free_b["full_lesson"]["slug"]
    paid_les_slug = paid_b["full_lesson"]["slug"]

    enrolled_learner = wave2_user_factory(prefix="t5_09_enr", roles=["client", "learner"])
    fresh_learner = wave2_user_factory(prefix="t5_09_new", roles=["client", "learner"])

    assert client.post(f"/api/v1/programmes/{free_slug}/enroll", headers=enrolled_learner.headers).status_code == 201
    chk = client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=enrolled_learner.headers).json()
    pay_obligation_via_stk(client, enrolled_learner.headers, chk["financial_obligation_id"], Decimal("2500.00"))

    # Immediate cancel creator's subscription (and expire)
    assert (
        client.post(
            "/api/v1/finance/subscriptions/cancel",
            headers=t.headers,
            json={"immediate": True, "reason": "Creator leaving platform"},
        ).status_code
        == 200
    )

    # Enrolled learner retains full access on BOTH free and paid programmes
    for slug, les_slug in ((free_slug, free_les_slug), (paid_slug, paid_les_slug)):
        assert client.get(f"/api/v1/learner/programmes/{slug}", headers=enrolled_learner.headers).status_code == 200
        assert (
            client.post(
                f"/api/v1/learner/programmes/{slug}/lessons/{les_slug}/heartbeat",
                headers=enrolled_learner.headers,
                json={"progress_seconds": 45},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/learner/programmes/{slug}/lessons/{les_slug}/complete",
                headers=enrolled_learner.headers,
                json={"progress_seconds": 60},
            ).status_code
            == 200
        )

    # New public discovery, preview, and enrolment/checkout fail closed
    assert client.get(f"/api/v1/programmes/{free_slug}").status_code == 404
    assert client.get(f"/api/v1/programmes/{paid_slug}").status_code == 404
    assert (
        client.get(
            f"/api/v1/programmes/{paid_slug}/lessons/{paid_b['preview_lesson']['slug']}/preview"
        ).status_code
        == 404
    )
    assert client.post(f"/api/v1/programmes/{free_slug}/enroll", headers=fresh_learner.headers).status_code in (403, 404)
    assert client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=fresh_learner.headers).status_code in (403, 404)


# =============================================================================
# T5-10: Moderation Cases Approve Endpoint Eligibility Guard
# =============================================================================


def test_t5_10_moderation_case_approve_eligibility_guard(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    moderator_actor,
):
    """T5-10: POST /administration/moderation/cases/{id}/actions (approve) blocks suspended programme reinstatement and keeps profile unpublished when sub expired."""
    t = therapist_factory(
        prefix="t5_10",
        sub_status="expired",
        period_start_offset=timedelta(days=-370),
        period_end_offset=timedelta(days=-5),
        is_published=False,
    )
    prog = Programme(
        id=uuid.uuid4(),
        creator_profile_id=t.profile_id,
        slug=f"t5-10-prog-{uuid.uuid4().hex[:8]}",
        title="Suspended Moderation Programme",
        summary="Summary",
        description="Description",
        pricing_type="free",
        price=Decimal("0.00"),
        currency="KES",
        publication_status="suspended",
    )
    db_session.add(prog)
    db_session.flush()

    prog_case = ModerationCase(
        id=uuid.uuid4(),
        case_reference=f"MOD-T5-P-{uuid.uuid4().hex[:6].upper()}",
        content_type="programme",
        content_id=prog.id,
        reason="Review suspended programme",
        status="under_review",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    prof_case = ModerationCase(
        id=uuid.uuid4(),
        case_reference=f"MOD-T5-PR-{uuid.uuid4().hex[:6].upper()}",
        content_type="profile",
        content_id=t.profile_id,
        reason="Review suspended profile",
        status="under_review",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db_session.add_all([prog_case, prof_case])
    db_session.flush()

    r_prog = client.post(
        f"/api/v1/administration/moderation/cases/{prog_case.id}/actions",
        headers=moderator_actor.headers,
        json={"action_type": "approve", "reason": "Attempt approval with expired sub"},
    )
    assert r_prog.status_code == 403
    db_session.refresh(prog)
    assert prog.publication_status == "suspended"

    r_prof = client.post(
        f"/api/v1/administration/moderation/cases/{prof_case.id}/actions",
        headers=moderator_actor.headers,
        json={"action_type": "approve", "reason": "Attempt profile approval with expired sub"},
    )
    assert r_prof.status_code == 200
    db_session.refresh(t.profile)
    assert t.profile.is_published is False


# =============================================================================
# T5-11 & T5-GAP-03: M6 Caveat #2 — Secondary Obligation Initiation & Settlement Blocks
# =============================================================================


def test_t5_11_m6_caveat_2_secondary_obligation_on_refund_cancelled_targets(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T5-11 & T5-GAP-03: Secondary/renewal obligations on refund-cancelled or immediately-cancelled targets cannot initiate STK (409) or settle (409)."""
    t = therapist_factory(prefix="t5_11", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers, days_ahead=3)

    # --- (a) Booking with ob1 + secondary pending ob2 ---
    bk_resp = client.post(
        "/api/v1/bookings/reserve",
        headers=client_actor.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "start_time": slot_start,
        },
    )
    assert bk_resp.status_code == 201
    booking_id = UUID(bk_resp.json()["data"]["booking_id"])

    ob1_resp = client.post(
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
    )
    assert ob1_resp.status_code == 201
    ob1_id = UUID(ob1_resp.json()["data"]["id"])

    # Seed pre-existing secondary pending obligation ob2 + a pre-initiated pending Payment for callback check
    ob2 = FinancialObligation(
        id=uuid.uuid4(),
        debtor_user_id=client_actor.user_id,
        obligation_type="session_payment",
        target_type="session",
        target_id=booking_id,
        amount_due=Decimal("2500.00"),
        amount_paid=Decimal("0.00"),
        currency="KES",
        status="pending",
        due_date=datetime.now(timezone.utc) + timedelta(hours=2),
    )
    db_session.add(ob2)
    db_session.flush()
    pre_init_ob2 = client.post(
        "/api/v1/payments/initiate",
        headers=client_actor.headers,
        json={
            "obligation_id": str(ob2.id),
            "provider_code": "mpesa_c2b",
            "phone_number": "0712345678",
            "amount": "2500.00",
            "currency": "KES",
        },
    )
    assert pre_init_ob2.status_code == 202
    pre_cb2 = pre_init_ob2.json()["data"]

    # Seed a third pending obligation ob3 (never initiated yet) to verify /payments/initiate rejects 409 without leaking Payment
    ob3 = FinancialObligation(
        id=uuid.uuid4(),
        debtor_user_id=client_actor.user_id,
        obligation_type="session_payment",
        target_type="session",
        target_id=booking_id,
        amount_due=Decimal("2500.00"),
        amount_paid=Decimal("0.00"),
        currency="KES",
        status="pending",
        due_date=datetime.now(timezone.utc) + timedelta(hours=2),
    )
    db_session.add(ob3)
    db_session.flush()

    init1, _, _ = pay_obligation_via_stk(client, client_actor.headers, ob1_id, Decimal("2500.00"))
    alloc1 = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init1["payment_id"]))
    ).scalar_one()

    # Full refund on ob1 cancels booking AND sibling open obligations (ob2, ob3)
    ref_bk = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": init1["payment_id"],
            "payment_allocation_id": str(alloc1.id),
            "amount": "2500.00",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Full booking refund",
        },
    )
    assert ref_bk.status_code == 200
    db_session.refresh(ob2)
    db_session.refresh(ob3)
    assert ob2.status == "cancelled"
    assert ob3.status == "cancelled"

    pay_count_before = db_session.scalar(select(func.count(Payment.id)).where(Payment.obligation_id == ob3.id))
    assert pay_count_before == 0
    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=client_actor.headers,
            json={
                "obligation_id": str(ob3.id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )
    assert db_session.scalar(select(func.count(Payment.id)).where(Payment.obligation_id == ob3.id)) == 0

    # Even if ob2 had a pre-initiated Payment, callback fails closed with 409
    cb2_resp = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            pre_cb2["checkout_request_id"],
            merchant_request_id=pre_cb2["merchant_request_id"],
            result_code=0,
            amount=Decimal("2500.00"),
        ),
    )
    assert cb2_resp.status_code == 409
    assert client.post(f"/api/v1/bookings/{booking_id}/confirm", headers=client_actor.headers, json={}).status_code in (402, 409)

    # --- (b) Subscription renewal obligation after refund-cancel AND after immediate cancel ---
    _, init_sub, _, _ = subscribe_therapist_via_stk(client, t.headers)
    alloc_sub = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_sub["payment_id"]))
    ).scalar_one()
    chk_ren = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    ob_ren_id = UUID(chk_ren["obligation_id"])

    ref_sub = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": init_sub["payment_id"],
            "payment_allocation_id": str(alloc_sub.id),
            "amount": "500.00",
            "currency": "KES",
            "refund_type": "partial",
            "reason": "Partial subscription refund revokes entitlement",
        },
    )
    assert ref_sub.status_code == 200
    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=t.headers,
            json={
                "obligation_id": str(ob_ren_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )
    assert db_session.scalar(select(func.count(Payment.id)).where(Payment.obligation_id == ob_ren_id)) == 0

    # Immediate cancel path on a fresh therapist with pre-existing renewal obligation
    t2 = therapist_factory(prefix="t5_11_imm", sub_status="active", is_published=True)
    chk_ren2 = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t2.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    ob_ren2_id = UUID(chk_ren2["obligation_id"])
    assert (
        client.post(
            "/api/v1/finance/subscriptions/cancel",
            headers=t2.headers,
            json={"immediate": True, "reason": "Immediate cancel before renewal paid"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=t2.headers,
            json={
                "obligation_id": str(ob_ren2_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )
    assert db_session.scalar(select(func.count(Payment.id)).where(Payment.obligation_id == ob_ren2_id)) == 0

    # --- (c) Partial refund on programme cancels open obligation & blocks top-up while permitting fresh checkout ---
    # Re-activate t's sub first so t can author & publish a paid programme
    subscribe_therapist_via_stk(client, t.headers)
    bundle_p = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("2000.00"))
    p_slug = bundle_p["programme"]["slug"]
    chk_p = client.post(f"/api/v1/programmes/{p_slug}/checkout", headers=client_actor.headers).json()
    p_ob_id = UUID(chk_p["financial_obligation_id"])
    p_init, _, _ = pay_obligation_via_stk(client, client_actor.headers, p_ob_id, Decimal("2000.00"))
    p_alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(p_init["payment_id"]))
    ).scalar_one()

    ref_p = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": p_init["payment_id"],
            "payment_allocation_id": str(p_alloc.id),
            "amount": "500.00",
            "currency": "KES",
            "refund_type": "partial",
            "reason": "Partial programme refund",
        },
    )
    assert ref_p.status_code == 200
    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=client_actor.headers,
            json={
                "obligation_id": str(p_ob_id),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "500.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )

    # Fresh re-purchase checkout succeeds
    re_chk = client.post(f"/api/v1/programmes/{p_slug}/checkout", headers=client_actor.headers)
    assert re_chk.status_code == 201
    re_ob_id = UUID(re_chk.json()["financial_obligation_id"])
    assert re_ob_id != p_ob_id
    pay_obligation_via_stk(client, client_actor.headers, re_ob_id, Decimal("2000.00"))
    assert client.get(f"/api/v1/learner/programmes/{p_slug}", headers=client_actor.headers).status_code == 200


# =============================================================================
# T5-12: POST /payments/obligations Targeting Dead / Ineligible Subscription IDs
# =============================================================================


@pytest.mark.parametrize(
    "sub_state",
    ["expired", "cancelled", "past_due", "future_active"],
)
def test_t5_12_create_obligation_dead_or_ineligible_subscription_targets(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    sub_state: str,
):
    """T5-12: Direct POST /payments/obligations targeting expired, cancelled, past_due, or future-dated active sub IDs returns 409."""
    if sub_state == "future_active":
        t = therapist_factory(
            prefix="t5_12_fut",
            sub_status="active",
            period_start_offset=timedelta(days=5),
            period_end_offset=timedelta(days=370),
        )
    elif sub_state == "expired":
        t = therapist_factory(
            prefix="t5_12_exp",
            sub_status="expired",
            period_start_offset=timedelta(days=-370),
            period_end_offset=timedelta(days=-5),
        )
    else:
        t = therapist_factory(prefix=f"t5_12_{sub_state}", sub_status=sub_state)

    sub_id = t.subscription.id
    before_count = db_session.scalar(
        select(func.count(FinancialObligation.id)).where(
            FinancialObligation.target_type == "subscription",
            FinancialObligation.target_id == sub_id,
        )
    )
    resp = client.post(
        "/api/v1/payments/obligations",
        headers=t.headers,
        json={
            "obligation_type": "subscription_payment",
            "target_type": "subscription",
            "target_id": str(sub_id),
            "amount_due": "2000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        },
    )
    assert resp.status_code == 409, f"Expected 409 for {sub_state}, got {resp.status_code}: {resp.text}"
    after_count = db_session.scalar(
        select(func.count(FinancialObligation.id)).where(
            FinancialObligation.target_type == "subscription",
            FinancialObligation.target_id == sub_id,
        )
    )
    assert after_count == before_count


# =============================================================================
# T5-13: Subscription Refund Revocation (Partial & Full) & Historical Allocation Replay
# =============================================================================


def test_t5_13_subscription_refund_revocation_and_allocation_replay(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
):
    """T5-13: Partial refund on settled annual sub revokes sub, reverses 4100/1000 GL, blocks all 3 modules, and blocks replay of Term-1/refunded allocations."""
    t = therapist_factory(prefix="t5_13", sub_status=None, is_published=False)
    # Term 1
    _, init_t1, _, _ = subscribe_therapist_via_stk(client, t.headers)
    alloc_t1 = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_t1["payment_id"]))
    ).scalar_one()
    # Term 2 renewal
    _, init_t2, _, _ = subscribe_therapist_via_stk(client, t.headers)
    alloc_t2 = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_t2["payment_id"]))
    ).scalar_one()

    assert client.post("/api/v1/professionals/me/profile/publish", headers=t.headers).status_code == 200
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers)

    # Partial refund on Term-2 allocation (500 -> net 1500 < 2000) immediately revokes sub
    ref = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": init_t2["payment_id"],
            "payment_allocation_id": str(alloc_t2.id),
            "amount": "500.00",
            "currency": "KES",
            "refund_type": "partial",
            "reason": "Partial subscription refund",
        },
    )
    assert ref.status_code == 200
    ref_id = UUID(ref.json()["data"]["id"])
    gl_tuples = get_ledger_entry_tuples_for_source(db_session, "refund", ref_id)
    assert ("4100", "debit", Decimal("500.00")) in gl_tuples
    assert ("1000", "credit", Decimal("500.00")) in gl_tuples

    db_session.refresh(t.profile)
    sub_row = db_session.execute(
        select(ProfessionalSubscription).where(
            ProfessionalSubscription.professional_profile_id == t.profile_id
        )
    ).scalar_one()
    assert sub_row.status == "cancelled"
    ob_t2 = db_session.get(FinancialObligation, alloc_t2.obligation_id)
    assert ob_t2 is not None and ob_t2.status == "cancelled"

    # Directory, bookings, authoring all blocked
    assert all(
        item["id"] != str(t.profile_id)
        for item in client.get("/api/v1/public/professionals", params={"limit": 100}).json()["items"]
    )
    assert (
        client.post(
            "/api/v1/bookings/reserve",
            headers=client_actor.headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "service_id": str(t.service_id),
                "start_time": slot_start,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/author/programmes",
            headers=t.headers,
            json={"title": "Blocked After Sub Refund", "pricing_type": "free", "price": "0.00"},
        ).status_code
        == 403
    )

    # Replaying either Term-1 historical allocation OR refunded Term-2 allocation returns 409
    for replay_alloc in (alloc_t1.id, alloc_t2.id):
        rep = client.post(
            "/api/v1/finance/subscriptions/activate",
            headers=t.headers,
            json={"plan_code": "therapist_annual_kes", "payment_allocation_id": str(replay_alloc)},
        )
        assert rep.status_code == 409, f"Expected 409 replay block for alloc {replay_alloc}, got {rep.status_code}"


# =============================================================================
# T5-14: Concurrent Checkout & Concurrent Callback Replay Stress
# =============================================================================


def test_t5_14_concurrent_checkout_and_callback_replay_stress(
    tmp_path,
    test_engine,
):
    """T5-14: 4-thread concurrent checkout produces 1 obligation; 4-thread identical STK callback produces 1 allocation, 1 activation event, 1 GL set."""
    conc_db_path = tmp_path / "t5_14_concurrency.db"
    conc_engine = create_engine(
        f"sqlite:///{conc_db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(conc_engine)
    ConcSession = sessionmaker(bind=conc_engine, expire_on_commit=False)

    try:
        with ConcSession() as s:
            pro_role = Role(id=uuid.uuid4(), name="professional", description="Professional")
            s.add(pro_role)
            u = User(
                id=uuid.uuid4(),
                email=f"conc_{uuid.uuid4().hex[:8]}@psychhub.ke",
                password_hash="hash",
                account_status="active",
                email_verified=True,
            )
            s.add(u)
            s.flush()
            s.add(UserRole(user_id=u.id, role_id=pro_role.id))
            prof = ProfessionalProfile(
                id=uuid.uuid4(),
                user_id=u.id,
                professional_title="Dr. Concurrency",
                bio="Concurrency test",
                default_hourly_rate=Decimal("2500.00"),
                currency="KES",
            )
            s.add(prof)
            plan = SubscriptionPlan(
                id=uuid.uuid4(),
                plan_code="therapist_annual_kes",
                name="Annual Therapist Subscription",
                billing_interval="annual",
                price=Decimal("2000.00"),
                currency="KES",
                is_active=True,
            )
            s.add(plan)
            s.add(
                PaymentProvider(
                    id=uuid.uuid4(),
                    code="mpesa_c2b",
                    name="Safaricom M-Pesa",
                    provider_type="mobile_money",
                    is_active=True,
                )
            )
            for code, name, atype, nbal in (
                ("1000", "Cash Clearing", "asset", "debit"),
                ("2100", "Escrow", "liability", "credit"),
                ("4100", "Subscription Revenue", "revenue", "credit"),
            ):
                s.add(
                    LedgerAccount(
                        id=uuid.uuid4(),
                        account_code=code,
                        account_name=name,
                        account_type=atype,
                        normal_balance=nbal,
                        currency="KES",
                        is_active=True,
                    )
                )
            raw_tok, tok_hash = generate_session_token()
            now = datetime.now(timezone.utc)
            s.add(
                AuthSession(
                    id=uuid.uuid4(),
                    user_id=u.id,
                    session_token_hash=tok_hash,
                    ip_address="127.0.0.1",
                    user_agent="ConcurrencyWorker",
                    is_revoked=False,
                    expires_at=now + timedelta(hours=24),
                    created_at=now,
                )
            )
            s.commit()
            user_id = u.id
            prof_id = prof.id
            hdr = {"Authorization": f"Bearer {raw_tok}"}

        from backend.app.api.dependencies.database import get_db

        conc_app = create_app(fail_on_db_error=False)
        conc_app.state.is_ready = True
        conc_app.state.db_engine = conc_engine

        def _conc_get_db():
            sess = ConcSession()
            try:
                yield sess
            finally:
                sess.close()

        conc_app.dependency_overrides[get_db] = _conc_get_db

        # 1. 4-thread concurrent checkout
        chk_barrier = threading.Barrier(4)
        chk_ob_ids: List[str] = []
        chk_errors: List[str] = []
        chk_lock = threading.Lock()

        def _checkout_worker():
            try:
                with TestClient(conc_app) as tc:
                    chk_barrier.wait(timeout=10)
                    r = tc.post(
                        "/api/v1/finance/subscriptions/checkout",
                        headers=hdr,
                        json={"plan_code": "therapist_annual_kes"},
                    )
                    with chk_lock:
                        if r.status_code == 201:
                            chk_ob_ids.append(r.json()["data"]["obligation_id"])
                        else:
                            chk_errors.append(f"{r.status_code}:{r.text}")
            except BaseException as exc:
                with chk_lock:
                    chk_errors.append(repr(exc))

        threads = [threading.Thread(target=_checkout_worker) for _ in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(timeout=20)
        assert not chk_errors, f"Concurrent checkout errors: {chk_errors}"
        assert len(chk_ob_ids) == 4
        assert len(set(chk_ob_ids)) == 1
        ob_id = chk_ob_ids[0]

        # 2. Initiate STK once, then replay identical ResultCode=0 callback across 4 threads
        with TestClient(conc_app) as tc:
            init_r = tc.post(
                "/api/v1/payments/initiate",
                headers=hdr,
                json={
                    "obligation_id": ob_id,
                    "provider_code": "mpesa_c2b",
                    "phone_number": "0712345678",
                    "amount": "2000.00",
                    "currency": "KES",
                },
            )
            assert init_r.status_code == 202
            init_d = init_r.json()["data"]

        cb_payload = build_stk_callback_payload(
            init_d["checkout_request_id"],
            merchant_request_id=init_d["merchant_request_id"],
            result_code=0,
            amount=Decimal("2000.00"),
            receipt_number=f"RCPCONC{uuid.uuid4().hex[:8].upper()}",
        )
        cb_barrier = threading.Barrier(4)
        cb_statuses: List[int] = []
        cb_results: List[str] = []
        cb_lock = threading.Lock()

        def _callback_worker():
            with TestClient(conc_app) as tc:
                cb_barrier.wait(timeout=10)
                r = post_mpesa_callback(tc, cb_payload, secret=WAVE2_WEBHOOK_SECRET)
                with cb_lock:
                    cb_statuses.append(r.status_code)
                    if r.status_code == 200:
                        cb_results.append(r.json()["data"]["status"])

        cb_threads = [threading.Thread(target=_callback_worker) for _ in range(4)]
        for th in cb_threads:
            th.start()
        for th in cb_threads:
            th.join(timeout=20)

        assert all(st == 200 for st in cb_statuses), f"Unexpected statuses: {cb_statuses}"
        assert cb_results.count("completed") == 1
        assert cb_results.count("duplicate") == 3

        with ConcSession() as verify_s:
            allocs = verify_s.scalars(
                select(PaymentAllocation).where(PaymentAllocation.obligation_id == UUID(ob_id))
            ).all()
            assert len(allocs) == 1
            act_events = verify_s.scalars(
                select(SubscriptionEvent).where(
                    SubscriptionEvent.professional_profile_id == prof_id,
                    SubscriptionEvent.event_type == "activated",
                )
            ).all()
            assert len(act_events) == 1
            assert_ledger_balanced_for_source(verify_s, "payment", UUID(init_d["payment_id"]))
            assert_ledger_balanced_for_source(verify_s, "payment_allocation", allocs[0].id)

        # 3. On PostgreSQL, also exercise real PG FOR UPDATE row locking across concurrent checkouts without leaving rows
        if test_engine.dialect.name == "postgresql":
            pg_setup = Session(bind=test_engine)
            pg_u_id = None
            pg_prof_id = None
            try:
                pg_u = User(
                    id=uuid.uuid4(),
                    email=f"pg_t5_14_{uuid.uuid4().hex[:8]}@psychhub.ke",
                    password_hash="hash",
                    account_status="active",
                    email_verified=True,
                )
                pg_setup.add(pg_u)
                pg_setup.flush()
                pg_u_id = pg_u.id
                pg_prof = ProfessionalProfile(
                    id=uuid.uuid4(),
                    user_id=pg_u.id,
                    professional_title="Dr. PG Lock",
                    bio="PG FOR UPDATE check",
                    default_hourly_rate=Decimal("2000.00"),
                    currency="KES",
                )
                pg_setup.add(pg_prof)
                pg_setup.commit()
                pg_prof_id = pg_prof.id

                pg_p = AuthenticatedPrincipal(
                    id=pg_u.id,
                    email=pg_u.email,
                    roles=["professional"],
                    account_status=AccountStatusEnum.ACTIVE,
                )
                pg_barrier = threading.Barrier(2)
                pg_errs: List[BaseException] = []

                def _pg_chk():
                    s_pg = Session(bind=test_engine)
                    s_pg.commit = s_pg.flush
                    try:
                        pg_barrier.wait(timeout=5)
                        FinanceService().initiate_subscription_checkout(
                            s_pg, pg_p, SubscriptionCheckoutRequest(plan_code="therapist_annual_kes")
                        )
                    except BaseException as exc:
                        pg_errs.append(exc)
                    finally:
                        s_pg.rollback()
                        s_pg.close()

                t1 = threading.Thread(target=_pg_chk)
                t2 = threading.Thread(target=_pg_chk)
                t1.start()
                t2.start()
                t1.join(timeout=15)
                t2.join(timeout=15)
                assert not pg_errs, f"PostgreSQL concurrent checkout error(s): {pg_errs!r}"
            finally:
                pg_setup.close()
                clean = Session(bind=test_engine)
                try:
                    if pg_prof_id:
                        clean.execute(delete(ProfessionalProfile).where(ProfessionalProfile.id == pg_prof_id))
                    if pg_u_id:
                        clean.execute(delete(User).where(User.id == pg_u_id))
                    clean.commit()
                finally:
                    clean.close()
    finally:
        conc_engine.dispose()


# =============================================================================
# T5-GAP-01: Non-Professional "client" With Committed Profile Blocked From Subscription Obligation
# =============================================================================


def test_t5_gap_01_client_with_committed_profile_blocked_from_subscription_obligation(
    client: TestClient,
    db_session: Session,
    client_actor,
):
    """T5-GAP-01 (F-01): client-only caller with a committed ProfessionalProfile receives 403 on POST /payments/obligations (subscription)."""
    prof = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=client_actor.user_id,
        professional_title="Draft Applicant",
        bio="Not yet verified",
        default_hourly_rate=Decimal("2000.00"),
        currency="KES",
        is_published=False,
    )
    db_session.add(prof)
    db_session.flush()

    resp = client.post(
        "/api/v1/payments/obligations",
        headers=client_actor.headers,
        json={
            "obligation_type": "subscription_payment",
            "target_type": "subscription",
            "target_id": str(prof.id),
            "amount_due": "2000.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat(),
        },
    )
    assert resp.status_code == 403
    assert (
        db_session.scalar(
            select(func.count(FinancialObligation.id)).where(
                FinancialObligation.debtor_user_id == client_actor.user_id,
                FinancialObligation.target_type == "subscription",
            )
        )
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(ProfessionalSubscription.id)).where(
                ProfessionalSubscription.professional_profile_id == prof.id
            )
        )
        == 0
    )


# =============================================================================
# T5-GAP-02: Sanitized 409 Response on IntegrityError in Callback
# =============================================================================


def test_t5_gap_02_integrity_error_callback_sanitized_409(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    monkeypatch,
):
    """T5-GAP-02 (F-02): IntegrityError during PaymentAllocation flush returns 409 without SQL, bind params, or constraint leakage."""
    t = therapist_factory(prefix="t5_gap02", sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_resp = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_c2b",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    )
    assert init_resp.status_code == 202
    init_d = init_resp.json()["data"]

    orig_flush = db_session.flush

    def _injected_flush(*args, **kwargs):
        if any(isinstance(obj, PaymentAllocation) for obj in db_session.new):
            raise IntegrityError(
                "INSERT INTO payment_allocations (id) VALUES (:id)",
                {"id": "secret_leak_probe"},
                Exception("UNIQUE constraint failed: payments.provider_receipt_number"),
            )
        return orig_flush(*args, **kwargs)

    monkeypatch.setattr(db_session, "flush", _injected_flush)

    cb_resp = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            init_d["checkout_request_id"],
            merchant_request_id=init_d["merchant_request_id"],
            result_code=0,
            amount=Decimal("2000.00"),
            receipt_number=f"RCPGAP02{uuid.uuid4().hex[:6].upper()}",
        ),
    )
    assert cb_resp.status_code == 409
    body_text = cb_resp.text
    for forbidden in ("INSERT INTO", "[SQL:", "[parameters:", "secret_leak_probe", "provider_receipt_number", "UNIQUE constraint"):
        assert forbidden not in body_text, f"Raw SQL/constraint detail leaked: {forbidden} in {body_text}"


# =============================================================================
# T5-GAP-04: Booking Confirm Therapist Rejection, Slot Conflict & Refund Guard
# =============================================================================


def test_t5_gap_04_booking_confirm_therapist_and_competitor_and_refund_guards(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    wave2_user_factory,
    finance_maker,
):
    """T5-GAP-04: Assigned therapist rejected (403); paid booking_request with claimed slot rejected (409); refund-cancelled confirm rejected."""
    t = therapist_factory(prefix="t5_gap04", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    c1 = wave2_user_factory(prefix="t5_g4_c1", roles=["client"])
    c2 = wave2_user_factory(prefix="t5_g4_c2", roles=["client"])
    slot_start = configure_availability_and_get_slot(client, t.profile_id, t.service_id, t.headers, days_ahead=5)

    # Create booking_request (slot_reservation_id=None) -> therapist accepts
    req_resp = client.post(
        "/api/v1/bookings/request",
        headers=c1.headers,
        json={
            "professional_profile_id": str(t.profile_id),
            "service_id": str(t.service_id),
            "requested_start_time": slot_start,
        },
    )
    assert req_resp.status_code == 201
    bk_id = req_resp.json()["data"]["id"]
    assert client.post(f"/api/v1/bookings/{bk_id}/accept", headers=t.headers, json={}).status_code == 200

    # (a) Assigned therapist calling /confirm -> 403
    assert client.post(f"/api/v1/bookings/{bk_id}/confirm", headers=t.headers, json={}).status_code == 403

    # (b) Pay bk_id without confirming, then competitor c2 reserves the same slot -> c1 confirm rejected (409)
    ob_c1 = client.post(
        "/api/v1/payments/obligations",
        headers=c1.headers,
        json={
            "obligation_type": "session_payment",
            "target_type": "session",
            "target_id": bk_id,
            "amount_due": "2500.00",
            "currency": "KES",
            "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
        },
    ).json()["data"]

    # Seed settled payment directly without calling callback so booking stays 'approved' with slot_reservation_id=None
    provider = db_session.execute(select(PaymentProvider).where(PaymentProvider.provider_type == "mobile_money")).scalars().first()
    pay_row = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-G4-{uuid.uuid4().hex[:8].upper()}",
        provider_id=provider.id,
        payer_user_id=c1.user_id,
        obligation_id=UUID(ob_c1["id"]),
        amount=Decimal("2500.00"),
        currency="KES",
        payment_purpose="session_payment",
        status="completed",
        provider_receipt_number=f"RCPG4{uuid.uuid4().hex[:8].upper()}",
    )
    db_session.add(pay_row)
    db_session.flush()
    alloc_row = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=pay_row.id,
        obligation_id=UUID(ob_c1["id"]),
        allocated_amount=Decimal("2500.00"),
        currency="KES",
    )
    db_session.add(alloc_row)
    ob_obj = db_session.get(FinancialObligation, UUID(ob_c1["id"]))
    ob_obj.amount_paid = Decimal("2500.00")
    ob_obj.status = "paid"
    # Expire bk_id's 15-min hold so competitor c2 can reserve the same slot before c1 confirms
    bk_obj = db_session.get(Booking, UUID(bk_id))
    assert bk_obj is not None
    if bk_obj.slot_reservation_id is not None:
        hold_res = db_session.get(SlotReservation, bk_obj.slot_reservation_id)
        assert hold_res is not None
        hold_res.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        hold_res.status = "expired"
    db_session.flush()

    assert (
        client.post(
            "/api/v1/bookings/reserve",
            headers=c2.headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "service_id": str(t.service_id),
                "start_time": slot_start,
            },
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/bookings/{bk_id}/confirm", headers=c1.headers, json={}).status_code == 409

    # (c) Refund-cancelled booking confirm -> 402/409
    assert (
        client.post(
            "/api/v1/payments/refunds",
            headers=finance_maker.headers,
            json={
                "payment_id": str(pay_row.id),
                "payment_allocation_id": str(alloc_row.id),
                "amount": "2500.00",
                "currency": "KES",
                "refund_type": "full",
                "reason": "Refund before confirm",
            },
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/bookings/{bk_id}/confirm", headers=c1.headers, json={}).status_code in (402, 409)


# =============================================================================
# T5-GAP-05: Callback Ordering, Hostile Metadata & >52-Char Receipt Rejection
# =============================================================================


def test_t5_gap_05_callback_ordering_hostile_metadata_and_long_receipt(
    client: TestClient,
    db_session: Session,
    therapist_factory,
):
    """T5-GAP-05 (F-04): ResultCode=1032 then ResultCode=0 -> 409; hostile payloads -> 400/422; >52 char MpesaReceiptNumber -> 422."""
    t = therapist_factory(prefix="t5_gap05", sub_status=None)
    chk = client.post(
        "/api/v1/finance/subscriptions/checkout",
        headers=t.headers,
        json={"plan_code": "therapist_annual_kes"},
    ).json()["data"]
    init_d = client.post(
        "/api/v1/payments/initiate",
        headers=t.headers,
        json={
            "obligation_id": chk["obligation_id"],
            "provider_code": "mpesa_c2b",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    co_id = init_d["checkout_request_id"]
    mr_id = init_d["merchant_request_id"]

    # Hostile payloads before settlement -> payment stays pending
    hostile_payloads: List[Dict[str, Any]] = [
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": True}, {"Name": "MpesaReceiptNumber", "Value": "RCPH1"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "NaN"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH2"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "Infinity"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH3"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "2000.001"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH4"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "2000.00"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH5"}, {"Name": "GatewayFee", "Value": "10.005"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "2000.00"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH6"}, {"Name": "GatewayFee", "Value": "-5.00"}]}}}},
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": "   ", "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "2000.00"}, {"Name": "MpesaReceiptNumber", "Value": "RCPH7"}]}}}},
        # >52 char MpesaReceiptNumber (60 chars -> would overflow VARCHAR(64) on TXN-RECEIPT-...)
        {"Body": {"stkCallback": {"MerchantRequestID": mr_id, "CheckoutRequestID": co_id, "ResultCode": 0, "ResultDesc": "OK", "CallbackMetadata": {"Item": [{"Name": "Amount", "Value": "2000.00"}, {"Name": "MpesaReceiptNumber", "Value": "R" * 60}]}}}},
    ]
    for hp in hostile_payloads:
        r = post_mpesa_callback(client, hp)
        assert r.status_code in (400, 422), f"Expected 400/422 for hostile payload, got {r.status_code}: {r.text}"

    # Non-UTF-8 / malformed body
    raw_bad = client.post(
        "/api/v1/payments/mpesa/callback",
        params={"secret": WAVE2_WEBHOOK_SECRET},
        content=b"\xff\xfe{invalid",
        headers={"Content-Type": "application/json"},
    )
    assert raw_bad.status_code in (400, 422)

    pay_row = db_session.get(Payment, UUID(init_d["payment_id"]))
    assert pay_row is not None and pay_row.status == "pending"

    # Failed callback (1032) BEFORE success callback (0)
    fail_cb = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            co_id,
            merchant_request_id=mr_id,
            result_code=1032,
            result_desc="Request cancelled by user",
        ),
    )
    assert fail_cb.status_code == 200
    db_session.refresh(pay_row)
    assert pay_row.status == "failed"

    late_ok = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            co_id,
            merchant_request_id=mr_id,
            result_code=0,
            amount=Decimal("2000.00"),
            receipt_number=f"RCPLATE{uuid.uuid4().hex[:6].upper()}",
        ),
    )
    assert late_ok.status_code == 409
    db_session.refresh(pay_row)
    assert pay_row.status == "failed"


# =============================================================================
# T5-GAP-06: Earnings Read Isolation & Internal Marketplace Event Mismatch Matrix
# =============================================================================


def test_t5_gap_06_internal_marketplace_and_payment_read_idor_matrix(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    wave2_user_factory,
    finance_maker,
):
    """T5-GAP-06: Therapist B GET /finance/earnings excludes Therapist A earnings; /internal/marketplace/events/payment-allocated rejects cross-purpose/wrong-payer/pending/refunded/conflicting allocations."""
    ta = therapist_factory(prefix="t5_g6_a", sub_status=None, is_published=False)
    tb = therapist_factory(prefix="t5_g6_b", sub_status="active", is_published=True)
    la = wave2_user_factory(prefix="t5_g6_la", roles=["client", "learner"])
    lb = wave2_user_factory(prefix="t5_g6_lb", roles=["client", "learner"])

    # Settle ta subscription (yields subscription allocation)
    _, sub_init, _, _ = subscribe_therapist_via_stk(client, ta.headers)
    sub_alloc = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(sub_init["payment_id"]))
    ).scalar_one()
    assert client.post("/api/v1/professionals/me/profile/publish", headers=ta.headers).status_code == 200

    paid_prog = create_published_programme(client, ta.headers, pricing_type="paid", price=Decimal("2000.00"))
    free_prog = create_published_programme(client, ta.headers, pricing_type="free", price=Decimal("0.00"))
    paid_slug = paid_prog["programme"]["slug"]
    free_slug = free_prog["programme"]["slug"]

    # Paid enrolment by la -> earns for ta (must not appear in tb's /finance/earnings)
    chk_la = client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=la.headers).json()
    init_la, _, _ = pay_obligation_via_stk(client, la.headers, chk_la["financial_obligation_id"], Decimal("2000.00"))
    alloc_la = db_session.execute(
        select(PaymentAllocation).where(PaymentAllocation.payment_id == UUID(init_la["payment_id"]))
    ).scalar_one()

    earn_tb = client.get("/api/v1/finance/earnings", headers=tb.headers)
    assert earn_tb.status_code == 200
    assert all(e["professional_profile_id"] == str(tb.profile_id) for e in earn_tb.json()["data"])

    # Cross-purpose (subscription allocation) -> 422
    assert (
        client.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            headers=finance_maker.headers,
            json={
                "payment_allocation_id": str(sub_alloc.id),
                "financial_obligation_id": str(sub_alloc.obligation_id),
                "payer_user_id": str(ta.user_id),
                "target_entity_id": paid_prog["programme"]["id"],
                "programme_id": paid_prog["programme"]["id"],
                "allocated_amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 422
    )

    # Wrong payer_user_id -> 422
    assert (
        client.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            headers=finance_maker.headers,
            json={
                "payment_allocation_id": str(alloc_la.id),
                "financial_obligation_id": str(alloc_la.obligation_id),
                "payer_user_id": str(lb.user_id),
                "target_entity_id": paid_prog["programme"]["id"],
                "programme_id": paid_prog["programme"]["id"],
                "allocated_amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 422
    )

    # Pending payment allocation -> 422
    chk_lb = client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=lb.headers).json()
    init_lb_pend = client.post(
        "/api/v1/payments/initiate",
        headers=lb.headers,
        json={
            "obligation_id": chk_lb["financial_obligation_id"],
            "provider_code": "mpesa_c2b",
            "phone_number": "0712345678",
            "amount": "2000.00",
            "currency": "KES",
        },
    ).json()["data"]
    pend_alloc = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=UUID(init_lb_pend["payment_id"]),
        obligation_id=UUID(chk_lb["financial_obligation_id"]),
        allocated_amount=Decimal("2000.00"),
        currency="KES",
    )
    db_session.add(pend_alloc)
    db_session.flush()
    assert (
        client.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            headers=finance_maker.headers,
            json={
                "payment_allocation_id": str(pend_alloc.id),
                "financial_obligation_id": chk_lb["financial_obligation_id"],
                "payer_user_id": str(lb.user_id),
                "target_entity_id": paid_prog["programme"]["id"],
                "programme_id": paid_prog["programme"]["id"],
                "allocated_amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 422
    )

    # Refunded allocation -> 422
    assert (
        client.post(
            "/api/v1/payments/refunds",
            headers=finance_maker.headers,
            json={
                "payment_id": init_la["payment_id"],
                "payment_allocation_id": str(alloc_la.id),
                "amount": "2000.00",
                "currency": "KES",
                "refund_type": "full",
                "reason": "Full refund before internal event replay",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            headers=finance_maker.headers,
            json={
                "payment_allocation_id": str(alloc_la.id),
                "financial_obligation_id": str(alloc_la.obligation_id),
                "payer_user_id": str(la.user_id),
                "target_entity_id": paid_prog["programme"]["id"],
                "programme_id": paid_prog["programme"]["id"],
                "allocated_amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 422
    )

    # Conflicting with free/other-alloc active enrolment -> 409
    assert client.post(f"/api/v1/programmes/{free_slug}/enroll", headers=lb.headers).status_code == 201
    # Create a separate settled paid allocation targeting a fresh paid programme vs active enrolment on paid_prog
    chk_la2 = client.post(f"/api/v1/programmes/{paid_slug}/checkout", headers=la.headers).json()
    init_la2, _, _ = pay_obligation_via_stk(client, la.headers, chk_la2["financial_obligation_id"], Decimal("2000.00"))
    # Now la has an active enrolment on paid_prog with alloc_la2; passing a distinct settled allocation -> 409
    prov_row = db_session.execute(select(PaymentProvider).where(PaymentProvider.provider_type == "mobile_money")).scalars().first()
    pay_dup = Payment(
        id=uuid.uuid4(),
        payment_reference=f"PAY-DUP-{uuid.uuid4().hex[:8].upper()}",
        provider_id=prov_row.id,
        payer_user_id=la.user_id,
        obligation_id=UUID(chk_la2["financial_obligation_id"]),
        amount=Decimal("2000.00"),
        currency="KES",
        payment_purpose="programme_purchase",
        status="completed",
        provider_receipt_number=f"RCPDUP{uuid.uuid4().hex[:8].upper()}",
    )
    db_session.add(pay_dup)
    db_session.flush()
    alloc_dup = PaymentAllocation(
        id=uuid.uuid4(),
        payment_id=pay_dup.id,
        obligation_id=UUID(chk_la2["financial_obligation_id"]),
        allocated_amount=Decimal("2000.00"),
        currency="KES",
    )
    db_session.add(alloc_dup)
    db_session.flush()
    assert (
        client.post(
            "/api/v1/internal/marketplace/events/payment-allocated",
            headers=finance_maker.headers,
            json={
                "payment_allocation_id": str(alloc_dup.id),
                "financial_obligation_id": chk_la2["financial_obligation_id"],
                "payer_user_id": str(la.user_id),
                "target_entity_id": paid_prog["programme"]["id"],
                "programme_id": paid_prog["programme"]["id"],
                "allocated_amount": "2000.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )


# =============================================================================
# T5-GAP-07: Two STK Race, GatewayFee Precedence, Payout/Refund Validation, Multi-Split Drift, Error/Health Leakage, Zero B2C
# =============================================================================


def test_t5_gap_07_two_stk_race_gateway_precedence_payout_validation_refund_drift_and_leakage(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    client_actor,
    finance_maker,
    finance_checker,
    monkeypatch,
):
    """T5-GAP-07 (F-05 & F-06): Verifies two-STK race, GatewayFee=0 precedence, payout/refund validation, multi-split refund zero drift, 500/health sanitization, and zero B2C ResultURL routes."""
    # (a) Two /payments/initiate on 1 obligation -> 1st callback 200, 2nd callback 409, 1 PaymentAllocation
    t = therapist_factory(prefix="t5_g7", sub_status="active", is_published=True)
    bundle = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("25.00"))
    chk = client.post(f"/api/v1/programmes/{bundle['programme']['slug']}/checkout", headers=client_actor.headers).json()
    ob_id = UUID(chk["financial_obligation_id"])

    init_1 = client.post(
        "/api/v1/payments/initiate",
        headers=client_actor.headers,
        json={"obligation_id": str(ob_id), "provider_code": "mpesa_c2b", "phone_number": "0712345678", "amount": "25.00", "currency": "KES"},
    ).json()["data"]
    init_2 = client.post(
        "/api/v1/payments/initiate",
        headers=client_actor.headers,
        json={"obligation_id": str(ob_id), "provider_code": "mpesa_c2b", "phone_number": "0712345678", "amount": "25.00", "currency": "KES"},
    ).json()["data"]

    # (b) GatewayFee=0 + TransactionCost=25 precedence in callback & reconciliation
    cb_1_payload = {
        "Body": {
            "stkCallback": {
                "MerchantRequestID": init_1["merchant_request_id"],
                "CheckoutRequestID": init_1["checkout_request_id"],
                "ResultCode": 0,
                "ResultDesc": "Success",
                "CallbackMetadata": {
                    "Item": [
                        {"Name": "Amount", "Value": 25.0},
                        {"Name": "MpesaReceiptNumber", "Value": f"RCPG71{uuid.uuid4().hex[:6].upper()}"},
                        {"Name": "TransactionCost", "Value": 25.0},
                        {"Name": "GatewayFee", "Value": 0.0},
                    ]
                },
            }
        }
    }
    assert post_mpesa_callback(client, cb_1_payload).status_code == 200

    cb_2_resp = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            init_2["checkout_request_id"],
            merchant_request_id=init_2["merchant_request_id"],
            result_code=0,
            amount=Decimal("25.00"),
            receipt_number=f"RCPG72{uuid.uuid4().hex[:6].upper()}",
        ),
    )
    assert cb_2_resp.status_code == 409
    allocs = db_session.scalars(select(PaymentAllocation).where(PaymentAllocation.obligation_id == ob_id)).all()
    assert len(allocs) == 1
    alloc = allocs[0]

    # Zero Account 5000 postings for init_1
    gw_txns = db_session.scalars(
        select(LedgerTransaction).where(
            LedgerTransaction.source_document_type == "payment",
            LedgerTransaction.source_document_id == UUID(init_1["payment_id"]),
            LedgerTransaction.transaction_type == "adjustment",
        )
    ).all()
    assert len(gw_txns) == 0

    now = datetime.now(timezone.utc)
    recon = client.post(
        "/api/v1/finance/reconciliation/run",
        headers=finance_maker.headers,
        json={
            "period_start": (now - timedelta(minutes=10)).isoformat(),
            "period_end": (now + timedelta(minutes=10)).isoformat(),
            "currency": "KES",
        },
    )
    assert recon.status_code == 200
    assert recon.json()["data"]["status"] == "balanced"
    assert recon.json()["data"]["discrepancy"] == "0.00"

    # (c) refund_type="full" with partial amount -> 422
    bad_full = client.post(
        "/api/v1/payments/refunds",
        headers=finance_maker.headers,
        json={
            "payment_id": init_1["payment_id"],
            "payment_allocation_id": str(alloc.id),
            "amount": "8.25",
            "currency": "KES",
            "refund_type": "full",
            "reason": "Mismatched full type",
        },
    )
    assert bad_full.status_code == 422

    # (d) Multi-split partial refund (25.00 as 8.25 + 8.25 + 8.50) -> balanced GL & zero rounding drift
    for idx, part in enumerate(("8.25", "8.25", "8.50")):
        rtype = "partial" if idx < 2 else "full"
        r = client.post(
            "/api/v1/payments/refunds",
            headers=finance_maker.headers,
            json={
                "payment_id": init_1["payment_id"],
                "payment_allocation_id": str(alloc.id),
                "amount": part,
                "currency": "KES",
                "refund_type": rtype,
                "reason": f"Split refund {idx + 1}",
            },
        )
        assert r.status_code == 200, r.text
        assert_ledger_balanced_for_source(db_session, "refund", UUID(r.json()["data"]["id"]))

    earning = db_session.execute(
        select(ProfessionalEarning).where(ProfessionalEarning.allocation_id == alloc.id)
    ).scalar_one()
    assert earning.status == "reversed"

    # (c2) Payout confirm whitespace ref & fail whitespace reason -> 422
    # Create a fresh settled earning for payout validation
    bundle_p = create_published_programme(client, t.headers, pricing_type="paid", price=Decimal("1000.00"))
    chk_p = client.post(f"/api/v1/programmes/{bundle_p['programme']['slug']}/checkout", headers=client_actor.headers).json()
    pay_obligation_via_stk(client, client_actor.headers, chk_p["financial_obligation_id"], Decimal("1000.00"))

    batch = client.post(
        "/api/v1/finance/payouts/batches",
        headers=finance_maker.headers,
        json={"professional_profile_id": str(t.profile_id), "currency": "KES"},
    )
    assert batch.status_code == 201
    p_id = batch.json()["data"]["id"]
    assert client.post(f"/api/v1/finance/payouts/{p_id}/approve", headers=finance_checker.headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/finance/payouts/{p_id}/confirm",
            headers=finance_checker.headers,
            json={"provider_payout_reference": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/finance/payouts/{p_id}/fail",
            headers=finance_checker.headers,
            json={"failure_reason": "   "},
        ).status_code
        == 422
    )

    # (e) /health/ready DB error sanitization, unhandled 500 sanitization & zero Daraja B2C ResultURL routes
    app_inst: FastAPI = client.app  # type: ignore[assignment]
    schema = app_inst.openapi()
    paths = list(schema.get("paths", {}).keys())
    b2c_paths = [p for p in paths if "b2c" in p.lower() or "resulturl" in p.lower() or "result_url" in p.lower()]
    assert b2c_paths == [], f"Unexpected Daraja B2C routes found: {b2c_paths}"

    class _BrokenEngine:
        def connect(self):
            raise OperationalError(
                "SELECT 1",
                {},
                Exception("FATAL password authentication failed for postgresql://postgres:2030@localhost:5432/psychhub_db"),
            )

    orig_engine = getattr(app_inst.state, "db_engine", None)
    orig_ready = getattr(app_inst.state, "is_ready", False)
    try:
        app_inst.state.is_ready = True
        app_inst.state.db_engine = _BrokenEngine()
        h_resp = client.get("/health/ready")
        assert h_resp.status_code == 503
        assert "postgresql://" not in h_resp.text
        assert "2030" not in h_resp.text
        assert "OperationalError" not in h_resp.text
        assert h_resp.json()["detail"] == "Database connectivity check failed."
    finally:
        app_inst.state.db_engine = orig_engine
        app_inst.state.is_ready = orig_ready

    # Unhandled 500 error sanitization check on isolated app instance
    iso_app = create_app(fail_on_db_error=False)

    @iso_app.get("/api/v1/_t5_boom")
    def _boom():
        raise RuntimeError("SECRET_DSN=postgresql://postgres:2030@localhost/psychhub_db")

    with TestClient(iso_app, raise_server_exceptions=False) as iso_tc:
        boom_resp = iso_tc.get("/api/v1/_t5_boom")
        assert boom_resp.status_code == 500
        assert "2030" not in boom_resp.text
        assert "postgresql://" not in boom_resp.text
        assert "SECRET_DSN" not in boom_resp.text


# =============================================================================
# T5-GAP-08: Explicit Booking Cancellation vs Case A Hold-Timeout Recovery (V2 / F-07)
# =============================================================================


def test_t5_gap_08_explicit_booking_cancellation_blocks_payment_and_preserves_case_a(
    client: TestClient,
    db_session: Session,
    therapist_factory,
    wave2_user_factory,
):
    """T5-GAP-08 (V2 / F-07):
    (a) Therapist-cancelled and client-cancelled unpaid bookings cancel open obligations and return 409 on /payments/initiate;
    (b) Pre-initiated STK callback arriving after explicit POST /bookings/{id}/cancel cannot resurrect booking to confirmed;
    (c) Genuine Case A hold-timeout (Booking.status='cancelled', SlotReservation.status='expired', 0 refunds) recovers cleanly.
    """
    t = therapist_factory(prefix="t5_g8", sub_status="active", is_published=True, service_price=Decimal("2500.00"))
    c1 = wave2_user_factory(prefix="t5_g8_c1", roles=["client"])
    c2 = wave2_user_factory(prefix="t5_g8_c2", roles=["client"])
    c3 = wave2_user_factory(prefix="t5_g8_c3", roles=["client"])
    c4 = wave2_user_factory(prefix="t5_g8_c4", roles=["client"])

    # Configure 7-day availability window and pick 4 distinct slots
    slots = configure_availability_and_get_slots(client, t.profile_id, t.service_id, t.headers, days_ahead=3)
    slot_a = slots[0]["start_time"]
    slot_b = slots[1]["start_time"]
    slot_c = slots[2]["start_time"]
    slot_d = slots[3]["start_time"]

    def _reserve_and_create_obligation(actor_headers: Dict[str, str], slot_iso: str) -> tuple[UUID, UUID, UUID]:
        res = client.post(
            "/api/v1/bookings/reserve",
            headers=actor_headers,
            json={
                "professional_profile_id": str(t.profile_id),
                "service_id": str(t.service_id),
                "start_time": slot_iso,
            },
        )
        assert res.status_code == 201, res.text
        data = res.json()["data"]
        bk_id = UUID(data["booking_id"])
        res_id = UUID(data["slot_reservation_id"])

        ob = client.post(
            "/api/v1/payments/obligations",
            headers=actor_headers,
            json={
                "obligation_type": "session_payment",
                "target_type": "session",
                "target_id": str(bk_id),
                "amount_due": "2500.00",
                "currency": "KES",
                "due_date": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
            },
        )
        assert ob.status_code == 201, ob.text
        return bk_id, res_id, UUID(ob.json()["data"]["id"])

    # (a1) Therapist-cancelled unpaid booking
    bk_ther, res_ther, ob_ther = _reserve_and_create_obligation(c1.headers, slot_a)
    cancel_ther = client.post(
        f"/api/v1/bookings/{bk_ther}/cancel",
        headers=t.headers,
        json={"cancellation_reason": "Therapist unavailable due to emergency"},
    )
    assert cancel_ther.status_code == 200, cancel_ther.text

    bk_ther_row = db_session.get(Booking, bk_ther)
    res_ther_row = db_session.get(SlotReservation, res_ther)
    ob_ther_row = db_session.get(FinancialObligation, ob_ther)
    db_session.refresh(bk_ther_row)
    db_session.refresh(res_ther_row)
    db_session.refresh(ob_ther_row)
    assert bk_ther_row.status == "cancelled"
    assert res_ther_row.status == "released"
    assert ob_ther_row.status == "cancelled"

    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=c1.headers,
            json={
                "obligation_id": str(ob_ther),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )

    # (a2) Client-cancelled unpaid booking
    bk_cli, res_cli, ob_cli = _reserve_and_create_obligation(c2.headers, slot_b)
    cancel_cli = client.post(
        f"/api/v1/bookings/{bk_cli}/cancel",
        headers=c2.headers,
        json={"cancellation_reason": "Client rescheduled plans before paying"},
    )
    assert cancel_cli.status_code == 200, cancel_cli.text

    bk_cli_row = db_session.get(Booking, bk_cli)
    res_cli_row = db_session.get(SlotReservation, res_cli)
    ob_cli_row = db_session.get(FinancialObligation, ob_cli)
    db_session.refresh(bk_cli_row)
    db_session.refresh(res_cli_row)
    db_session.refresh(ob_cli_row)
    assert bk_cli_row.status == "cancelled"
    assert res_cli_row.status == "released"
    assert ob_cli_row.status == "cancelled"

    assert (
        client.post(
            "/api/v1/payments/initiate",
            headers=c2.headers,
            json={
                "obligation_id": str(ob_cli),
                "provider_code": "mpesa_c2b",
                "phone_number": "0712345678",
                "amount": "2500.00",
                "currency": "KES",
            },
        ).status_code
        == 409
    )
    assert (
        db_session.scalar(
            select(func.count(Payment.id)).where(Payment.obligation_id.in_([ob_ther, ob_cli]))
        )
        == 0
    )

    # (b) Pre-initiated STK push followed by explicit POST /bookings/{id}/cancel -> STK callback 409 (no resurrection)
    bk_pre, res_pre, ob_pre = _reserve_and_create_obligation(c3.headers, slot_c)
    init_pre = client.post(
        "/api/v1/payments/initiate",
        headers=c3.headers,
        json={
            "obligation_id": str(ob_pre),
            "provider_code": "mpesa_c2b",
            "phone_number": "0712345678",
            "amount": "2500.00",
            "currency": "KES",
        },
    )
    assert init_pre.status_code == 202, init_pre.text
    pre_data = init_pre.json()["data"]

    reason_pre = "Therapist cancelled before client completed STK"
    cancel_pre = client.post(
        f"/api/v1/bookings/{bk_pre}/cancel",
        headers=t.headers,
        json={"cancellation_reason": reason_pre},
    )
    assert cancel_pre.status_code == 200, cancel_pre.text

    cb_pre = post_mpesa_callback(
        client,
        build_stk_callback_payload(
            pre_data["checkout_request_id"],
            merchant_request_id=pre_data["merchant_request_id"],
            result_code=0,
            amount=Decimal("2500.00"),
            receipt_number=f"RCPG8PRE{uuid.uuid4().hex[:6].upper()}",
        ),
    )
    assert cb_pre.status_code == 409, cb_pre.text

    bk_pre_row = db_session.get(Booking, bk_pre)
    res_pre_row = db_session.get(SlotReservation, res_pre)
    db_session.refresh(bk_pre_row)
    db_session.refresh(res_pre_row)
    assert bk_pre_row.status == "cancelled"
    assert bk_pre_row.cancellation_reason == reason_pre
    assert res_pre_row.status == "released"
    assert (
        db_session.scalar(select(func.count(SessionModel.id)).where(SessionModel.booking_id == bk_pre))
        == 0
    )
    assert (
        db_session.scalar(
            select(func.count(PaymentAllocation.id)).where(PaymentAllocation.obligation_id == ob_pre)
        )
        == 0
    )

    # Direct PaymentIntegrationService guard: explicit cancellation cannot be resurrected
    with pytest.raises(ConflictError):
        PaymentIntegrationService(db_session).process_payment_fulfilled(
            PaymentFulfilledEvent(
                target_id=bk_pre,
                payment_reference="DIRECT-EXPLICIT-CANCEL-TEST",
                amount=Decimal("2500.00"),
                currency="KES",
            )
        )
    db_session.refresh(bk_pre_row)
    db_session.refresh(res_pre_row)
    assert bk_pre_row.status == "cancelled"
    assert res_pre_row.status == "released"

    # (c) Genuine Case A hold-timeout recovery (Booking.status='cancelled', SlotReservation.status='expired', 0 refunds)
    bk_case_a, res_case_a, ob_case_a = _reserve_and_create_obligation(c4.headers, slot_d)
    bk_a_row = db_session.get(Booking, bk_case_a)
    res_a_row = db_session.get(SlotReservation, res_case_a)
    bk_a_row.status = "cancelled"
    bk_a_row.cancellation_reason = "15-minute checkout hold expired"
    res_a_row.status = "expired"
    res_a_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db_session.commit()

    init_a, cb_a, _ = pay_obligation_via_stk(client, c4.headers, str(ob_case_a), Decimal("2500.00"))
    assert cb_a["data"]["status"] == "completed"
    db_session.refresh(bk_a_row)
    db_session.refresh(res_a_row)
    assert bk_a_row.status == "confirmed"
    assert bk_a_row.cancellation_reason is None
    assert res_a_row.status == "confirmed"
    assert (
        db_session.scalar(select(func.count(SessionModel.id)).where(SessionModel.booking_id == bk_case_a))
        == 1
    )
    assert_ledger_balanced_for_source(db_session, "payment", UUID(init_a["payment_id"]))
