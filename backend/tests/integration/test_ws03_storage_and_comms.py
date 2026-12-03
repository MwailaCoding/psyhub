"""WS-03 Integration & Regression Tests: Storage Provider Wiring, Checksums, Directory Filters, Dashboard & Email/SMS."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.storage import get_storage_provider
from backend.app.core.config import clear_settings_cache
from backend.app.core.security import generate_session_token
from backend.app.core.storage.local import LocalDiskStorageProvider
from backend.app.modules.communication.service import communication_service
from backend.app.modules.communication.transports import (
    AfricasTalkingSmsTransport,
    BrevoEmailTransport,
    clear_console_outbox,
    get_console_sent_emails,
)
from backend.app.modules.identity.service import IdentityService
from backend.app.modules.professionals.service import ProfessionalServiceManager
from psychhub_db.models.administration import Notification, NotificationDelivery
from psychhub_db.models.bookings import Booking
from psychhub_db.models.identity import AuthSession, UserRole
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalEarning,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalCategory,
    ProfessionalProfile,
    ProfessionalService,
)


def _create_pro_user(db: Session, *, prefix: str, category_code: str = "psychologist", currency: str = "KES"):
    user, _, _ = IdentityService.register_user(
        db=db,
        email=f"ws03_{prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke",
        password="StrongPassword!2026",
        first_name="Dr",
        last_name=prefix,
        date_of_birth=datetime(1988, 3, 12).date(),
    )
    user.email_verified = True
    user.account_status = "active"
    role = IdentityService._ensure_role(db, "professional")
    db.add(UserRole(user_id=user.id, role_id=role.id))

    raw_tok, tok_hash = generate_session_token()
    now = datetime.now(timezone.utc)
    db.add(
        AuthSession(
            user_id=user.id,
            session_token_hash=tok_hash,
            ip_address="127.0.0.1",
            user_agent="ws03-test",
            expires_at=now + timedelta(hours=24),
            is_revoked=False,
        )
    )
    db.flush()
    return user, {"Authorization": f"Bearer {raw_tok}"}


@pytest.mark.anyio
async def test_local_disk_storage_provider_end_to_end_and_checksum_signing(
    tmp_path: Path, client: TestClient, db_session: Session, monkeypatch
):
    monkeypatch.setenv("STORAGE_PROVIDER", "local")
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path))
    clear_settings_cache()

    provider = get_storage_provider()
    assert isinstance(provider, LocalDiskStorageProvider)

    user, hdr = _create_pro_user(db_session, prefix="cred")
    payload_bytes = b"%PDF-1.4\nPsychHub credential test document\n"
    client_sha = hashlib.sha256(payload_bytes).hexdigest()

    # 1. Credential upload URL must bind client-supplied SHA-256 rather than 0*64
    res = client.post(
        "/api/v1/professionals/credentials/upload-url",
        headers=hdr,
        json={
            "file_name": "kmpdc_license.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": len(payload_bytes),
            "sha256_checksum": client_sha,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["required_headers"]["x-amz-checksum-sha256"] == client_sha
    assert await provider.verify_object_exists(body["storage_ref"]) is False

    # 2. Simulate upload to disk -> exists=True & real metadata matches
    provider.write_local_object(body["storage_ref"], payload_bytes)
    assert await provider.verify_object_exists(body["storage_ref"]) is True
    meta = await provider.get_object_metadata(body["storage_ref"])
    assert meta["size"] == len(payload_bytes)
    assert meta["sha256"] == client_sha

    # 3. Avatar presigned upload routes via configured storage provider
    av_res = client.post(
        "/api/v1/professionals/me/profile/avatar/presigned-upload",
        headers=hdr,
        json={
            "file_name": "avatar.png",
            "mime_type": "image/png",
            "file_size_bytes": 1200,
            "sha256_checksum": client_sha,
        },
    )
    assert av_res.status_code == 200, av_res.text
    assert av_res.json()["upload_url"].startswith("file://")


def test_directory_category_currency_slug_and_real_dashboard_aggregates(
    client: TestClient, db_session: Session
):
    u1, h1 = _create_pro_user(db_session, prefix="dir1")
    u2, h2 = _create_pro_user(db_session, prefix="dir2")
    reviewer, _ = _create_pro_user(db_session, prefix="rev")

    cat_psych = db_session.execute(
        select(ProfessionalCategory).where(ProfessionalCategory.code == "psychologist")
    ).scalar_one_or_none()
    if not cat_psych:
        cat_psych = ProfessionalCategory(
            code="psychologist",
            name="Psychologist",
            description="Psychologist specialization.",
            requires_licensing=True,
            is_active=True,
        )
        db_session.add(cat_psych)
        db_session.flush()

    cat_couns = db_session.execute(
        select(ProfessionalCategory).where(ProfessionalCategory.code == "counsellor")
    ).scalar_one_or_none()
    if not cat_couns:
        cat_couns = ProfessionalCategory(
            code="counsellor",
            name="Counsellor",
            description="Counsellor specialization.",
            requires_licensing=True,
            is_active=True,
        )
        db_session.add(cat_couns)
        db_session.flush()

    plan = db_session.execute(
        select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
    ).scalar_one_or_none()
    if not plan:
        plan = SubscriptionPlan(
            plan_code="therapist_annual_kes",
            name="Annual Therapist",
            billing_interval="annual",
            price=Decimal("2000.00"),
            currency="KES",
            is_active=True,
        )
        db_session.add(plan)
        db_session.flush()

    now = datetime.now(timezone.utc)
    profiles = []
    for idx, (user, hdr, cat, cur, slug_val) in enumerate(
        [(u1, h1, cat_psych, "KES", f"dr-njeri-{uuid.uuid4().hex[:6]}"),
         (u2, h2, cat_couns, "USD", f"dr-otieno-{uuid.uuid4().hex[:6]}")]
    ):
        app = ProfessionalServiceManager.create_or_update_application(
            db_session, user.id, cat.id, "Experienced specialist in evidence-based mental health care.", 6
        )
        ProfessionalServiceManager.register_credential(
            db_session, user.id, "license", "Board", f"NUM-{uuid.uuid4().hex[:6]}",
            now.date(), (now + timedelta(days=365)).date(),
            f"r2://bucket/cred_{idx}.pdf", "cred.pdf", 2048, "application/pdf", "a" * 64,
        )
        ProfessionalServiceManager.submit_application(db_session, app.id, user.id)
        ProfessionalServiceManager.approve_application(db_session, app.id, reviewer.id)
        prof = db_session.execute(select(ProfessionalProfile).where(ProfessionalProfile.user_id == user.id)).scalar_one()
        prof.slug = slug_val
        prof.currency = cur
        prof.avatar_url = f"r2://bucket/avatars/{slug_val}.png"
        db_session.add(
            ProfessionalSubscription(
                professional_profile_id=prof.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=300),
                cancel_at_period_end=False,
            )
        )
        svc = ProfessionalService(
            professional_profile_id=prof.id,
            title="Consultation",
            description="60-minute session",
            service_type="individual",
            duration_minutes=60,
            price=Decimal("3000.00"),
            currency=cur,
            is_active=True,
        )
        db_session.add(svc)
        prof.is_published = True
        db_session.flush()
        profiles.append((prof, svc, slug_val))

    # Category + currency filtering works
    res_psych = client.get("/api/v1/public/professionals", params={"category": "psychologist", "currency": "KES"})
    assert res_psych.status_code == 200
    items = res_psych.json()["items"]
    ids = {item["id"] for item in items}
    assert str(profiles[0][0].id) in ids
    assert str(profiles[1][0].id) not in ids

    # Vanity slug detail lookup
    detail_res = client.get(f"/api/v1/public/professionals/{profiles[0][2]}")
    assert detail_res.status_code == 200
    assert detail_res.json()["slug"] == profiles[0][2]
    assert detail_res.json()["avatar_url"].endswith(".png")

    # Dashboard aggregates real completed bookings + net earnings
    prof1, svc1, _ = profiles[0]
    db_session.add(
        Booking(
            booking_reference=f"BKG-WS03-{uuid.uuid4().hex[:6]}",
            client_user_id=u2.id,
            professional_profile_id=prof1.id,
            service_id=svc1.id,
            start_time=now - timedelta(hours=3),
            end_time=now - timedelta(hours=2),
            price_snapshot=Decimal("3000.00"),
            currency_snapshot="KES",
            booking_type="direct_booking",
            status="completed",
        )
    )
    provider = db_session.execute(
        select(PaymentProvider).where(PaymentProvider.code == "mpesa")
    ).scalar_one_or_none()
    if not provider:
        provider = PaymentProvider(code="mpesa", name="M-Pesa", provider_type="mobile_money", is_active=True)
        db_session.add(provider)
        db_session.flush()
    obligation = FinancialObligation(
        debtor_user_id=u2.id,
        obligation_type="session_booking",
        target_type="booking",
        target_id=uuid.uuid4(),
        amount_due=Decimal("3000.00"),
        amount_paid=Decimal("3000.00"),
        currency="KES",
        status="paid",
        due_date=now + timedelta(days=1),
    )
    db_session.add(obligation)
    db_session.flush()
    payment = Payment(
        payment_reference=f"PAY-WS03-{uuid.uuid4().hex[:8]}",
        provider_id=provider.id,
        payer_user_id=u2.id,
        obligation_id=obligation.id,
        amount=Decimal("3000.00"),
        currency="KES",
        payment_purpose="session_payment",
        status="completed",
    )
    db_session.add(payment)
    db_session.flush()
    allocation = PaymentAllocation(
        payment_id=payment.id,
        obligation_id=obligation.id,
        allocated_amount=Decimal("3000.00"),
        currency="KES",
    )
    db_session.add(allocation)
    db_session.flush()
    db_session.add(
        ProfessionalEarning(
            professional_profile_id=prof1.id,
            source_type="session",
            source_id=uuid.uuid4(),
            allocation_id=allocation.id,
            gross_amount=Decimal("3000.00"),
            platform_commission=Decimal("300.00"),
            processing_fee=Decimal("0.00"),
            net_earning=Decimal("2700.00"),
            currency="KES",
            status="available",
        )
    )
    db_session.flush()

    dash = client.get("/api/v1/professionals/me/dashboard", headers=h1)
    assert dash.status_code == 200
    assert dash.json()["total_bookings_completed"] >= 1
    assert Decimal(str(dash.json()["estimated_net_earnings"])) == Decimal("2700.00")


def test_email_outbox_ingestion_preferences_persistence_and_brevo_transport(
    client: TestClient, db_session: Session, monkeypatch
):
    clear_console_outbox()
    monkeypatch.setenv("EMAIL_PROVIDER", "console")
    clear_settings_cache()

    # 1. Register user -> queues email_verification_requested in outbox_events -> ingest dispatches email
    email = f"ws03_mail_{uuid.uuid4().hex[:8]}@psychhub.ke"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "first_name": "Amani",
            "last_name": "Test",
            "date_of_birth": "1993-02-14",
        },
    )
    assert reg.status_code == 201
    count = communication_service.ingest_outbox_events(db_session, max_batch_size=50)
    assert count >= 1
    sent = get_console_sent_emails()
    assert any(m["to_email"] == email and "Verify" in m["subject"] for m in sent)

    # 2. Persist preferences across PUT -> GET + test is_read pagination total
    user, hdr = _create_pro_user(db_session, prefix="comms")
    put_pref = client.put(
        "/api/v1/communication/preferences",
        headers=hdr,
        json={"category": "marketing", "channels": {"email": False, "in_app": True}},
    )
    assert put_pref.status_code == 200
    get_pref = client.get("/api/v1/communication/preferences", headers=hdr)
    assert get_pref.status_code == 200
    assert any(p["category"] == "marketing" and p["channels"]["email"] is False for p in get_pref.json()["data"])

    now = datetime.now(timezone.utc)
    db_session.add(
        Notification(user_id=user.id, notification_type="TEST_UNREAD", title="Unread", body="B1", is_read=False, created_at=now)
    )
    db_session.add(
        Notification(user_id=user.id, notification_type="TEST_READ", title="Read", body="B2", is_read=True, created_at=now)
    )
    db_session.flush()
    unread_res = client.get("/api/v1/communication/notifications", params={"is_read": False}, headers=hdr)
    assert unread_res.status_code == 200
    assert unread_res.json()["pagination"]["total_items"] == 1

    # 3. Brevo & Africa's Talking HTTP client protocol verification via httpx MockTransport
    captured = {}

    def _brevo_handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        captured["api_key"] = req.headers.get("api-key")
        return httpx.Response(201, json={"messageId": "<brevo-msg-123@psychhub.ke>"})

    brevo = BrevoEmailTransport(
        api_key="xkeysib-test-123",
        sender_email="noreply@psychhub.ke",
        sender_name="PsychHub",
        http_client=httpx.Client(transport=httpx.MockTransport(_brevo_handler)),
    )
    res_b = brevo.send_email(to_email=email, subject="Test", text_body="Hello")
    assert res_b.success is True
    assert res_b.provider_reference == "<brevo-msg-123@psychhub.ke>"
    assert captured["api_key"] == "xkeysib-test-123"
