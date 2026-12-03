"""WS-02 Integration & Regression Tests: Auth, Token Purpose, Cookie Flags, Rate Limit & RBAC Guards."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.auth.dependencies import get_optional_principal as core_get_optional_principal
from backend.app.core.config import clear_settings_cache
from backend.app.core.exceptions import AuthenticationError
from backend.app.core.security import generate_session_token
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import Announcement
from psychhub_db.models.audit import SensitiveAccessEvent
from psychhub_db.models.bookings import Booking, SessionModel
from psychhub_db.models.engagements import (
    ClientProfessionalRelationship,
    IntakeForm,
    IntakeQuestion,
    IntakeSubmission,
)
from psychhub_db.models.events import OutboxEvent
from psychhub_db.models.identity import AuthSession, Role, User, UserProfile, UserRole
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService


def _create_user_with_roles(
    db: Session,
    *,
    prefix: str,
    roles: list[str],
    phone_number: str | None = None,
) -> tuple[User, dict[str, str]]:
    email = f"ws02_{prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke"
    user, _, _ = IdentityService.register_user(
        db=db,
        email=email,
        password="StrongPassword!2026",
        first_name="Test",
        last_name=prefix,
        phone_number=phone_number,
        date_of_birth=datetime(1992, 5, 10).date(),
    )
    user.email_verified = True
    user.account_status = "active"
    for r_name in roles:
        role = IdentityService._ensure_role(db, r_name)
        exists = db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role.id)
        ).scalar_one_or_none()
        if not exists:
            db.add(UserRole(user_id=user.id, role_id=role.id))
    raw_tok, tok_hash = generate_session_token()
    now = datetime.now(timezone.utc)
    db.add(
        AuthSession(
            user_id=user.id,
            session_token_hash=tok_hash,
            ip_address="127.0.0.1",
            user_agent="ws02-test",
            expires_at=now + timedelta(hours=24),
            is_revoked=False,
        )
    )
    db.flush()
    return user, {"Authorization": f"Bearer {raw_tok}"}


def test_cross_purpose_token_rejected_and_outbox_persisted(client: TestClient, db_session: Session):
    IdentityService.reset_login_rate_limits()
    email = f"ws02_purpose_{uuid.uuid4().hex[:8]}@psychhub.ke"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "first_name": "Token",
            "last_name": "Purpose",
            "date_of_birth": "1990-01-15",
        },
    )
    assert reg.status_code == 201
    ver_token = reg.json()["verification_token_debug"]
    assert ver_token

    # Verification token must NOT be accepted on reset-password
    bad_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": ver_token, "new_password": "NewStrongPassword!2026"},
    )
    assert bad_reset.status_code in (400, 410)

    # Verify email succeeds
    ok_ver = client.post("/api/v1/auth/verify-email", json={"token": ver_token})
    assert ok_ver.status_code == 200

    # Forgot password issues password_reset token & queues OutboxEvent
    user = db_session.execute(select(User).where(User.email == email)).scalar_one()
    reset_tok = IdentityService.forgot_password(db=db_session, email=email)
    assert reset_tok
    outbox_row = db_session.execute(
        select(OutboxEvent).where(
            OutboxEvent.aggregate_id == str(user.id),
            OutboxEvent.event_type == "psychhub.identity.auth.password_reset_requested",
        )
    ).scalar_one_or_none()
    assert outbox_row is not None

    # Password reset token must NOT be accepted on verify-email
    bad_ver = client.post("/api/v1/auth/verify-email", json={"token": reset_tok})
    assert bad_ver.status_code in (400, 410)

    # Password reset succeeds on reset-password
    ok_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_tok, "new_password": "UpdatedStrongPassword!2026"},
    )
    assert ok_reset.status_code == 200


def test_verification_token_debug_hidden_in_production_and_cookie_flags_honored(
    client: TestClient, db_session: Session, monkeypatch
):
    IdentityService.reset_login_rate_limits()
    # 1. Staging/production hides verification_token_debug while keeping ValidatedAppSettings valid
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("APP_DEBUG", "false")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("APP_SECRET_KEY", "staging_strong_random_secret_key_32_characters_long_abc")
    monkeypatch.setenv("CORS_ORIGINS", "https://staging.psychhub.ke")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://postgres:2030@db.staging.internal:5432/psychhub_db")
    monkeypatch.setenv("REDIS_URL", "redis://redis.staging.internal:6379/0")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "staging_r2_secret_access_key_123456")
    clear_settings_cache()

    email = f"ws02_prod_{uuid.uuid4().hex[:8]}@psychhub.ke"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!2026",
            "first_name": "Prod",
            "last_name": "Safe",
            "date_of_birth": "1991-06-01",
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["verification_token_debug"] is None

    # 2. Switch back to development with SESSION_COOKIE_SECURE=false and verify cookie flags + rate limit
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "2")
    clear_settings_cache()

    user = db_session.execute(select(User).where(User.email == email)).scalar_one()
    user.account_status = "active"
    user.email_verified = True
    db_session.flush()

    r1 = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!2026"})
    assert r1.status_code == 200
    set_cookie_hdr = r1.headers.get("set-cookie", "")
    assert "psychhub_session=" in set_cookie_hdr
    assert "Secure" not in set_cookie_hdr

    r2 = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!2026"})
    assert r2.status_code == 200
    r3 = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!2026"})
    assert r3.status_code == 429
    IdentityService.reset_login_rate_limits()


@pytest.mark.anyio
async def test_core_x_test_user_id_header_rejected_by_default(monkeypatch):
    from starlette.requests import Request

    monkeypatch.delenv("PSYCHHUB_ENABLE_TEST_AUTH_BYPASS", raising=False)
    req = Request({"type": "http", "headers": [], "method": "GET", "path": "/"})
    with pytest.raises(AuthenticationError):
        await core_get_optional_principal(
            request=req,
            authorization=None,
            x_test_user_id=str(uuid.uuid4()),
            x_test_roles="super_admin",
            x_test_status="active",
        )


def test_ws02_authorization_guards_intake_announcements_complaints_and_jitsi(
    client: TestClient, db_session: Session
):
    c_user, c_hdr = _create_user_with_roles(db_session, prefix="cli", roles=["client"])
    other_user, o_hdr = _create_user_with_roles(db_session, prefix="oth", roles=["client"])
    pro_user, p_hdr = _create_user_with_roles(db_session, prefix="pro", roles=["professional"])
    staff_user, s_hdr = _create_user_with_roles(db_session, prefix="adm", roles=["platform_admin"])

    prof = ProfessionalProfile(
        user_id=pro_user.id,
        professional_title="Dr. Guard",
        bio="Bio",
        default_hourly_rate=Decimal("3000.00"),
        currency="KES",
    )
    db_session.add(prof)
    db_session.flush()

    rel = ClientProfessionalRelationship(
        client_user_id=c_user.id,
        professional_profile_id=prof.id,
        status="pending",
    )
    db_session.add(rel)
    db_session.flush()

    # Client cannot self-accept relationship
    self_acc = client.post(f"/api/v1/engagements/relationships/{rel.id}/accept", headers=c_hdr)
    assert self_acc.status_code == 403

    # Professional accepts -> active
    pro_acc = client.post(f"/api/v1/engagements/relationships/{rel.id}/accept", headers=p_hdr)
    assert pro_acc.status_code == 200

    # Intake form + submission review guard + SensitiveAccessEvent on GET
    form = IntakeForm(title="WS02 Form", version=1)
    db_session.add(form)
    db_session.flush()
    q = IntakeQuestion(intake_form_id=form.id, question_key="q1", question_text="Q", question_type="text", display_order=1, is_required=False)
    db_session.add(q)
    sub = IntakeSubmission(intake_form_id=form.id, client_user_id=c_user.id, relationship_id=rel.id, submission_status="submitted")
    db_session.add(sub)
    db_session.flush()

    # Arbitrary other user cannot mark intake reviewed
    bad_rev = client.post(f"/api/v1/intake/submissions/{sub.id}/review", headers=o_hdr)
    assert bad_rev.status_code == 403

    # Assigned practitioner gets intake -> logs SensitiveAccessEvent
    get_sub = client.get(
        f"/api/v1/intake/submissions/{sub.id}",
        params={"access_reason": "Pre-session clinical triage review"},
        headers=p_hdr,
    )
    assert get_sub.status_code == 200
    audit_ev = db_session.execute(
        select(SensitiveAccessEvent).where(
            SensitiveAccessEvent.target_record_id == sub.id,
            SensitiveAccessEvent.accessor_user_id == pro_user.id,
        )
    ).scalar_one_or_none()
    assert audit_ev is not None

    # Staff cohort announcement requires staff auth
    ann = Announcement(
        title="Internal Ops Notice",
        body="Staff only",
        announcement_type="info",
        target_audience="staff",
        is_active=True,
        starts_at=datetime.now(timezone.utc) - timedelta(hours=1),
        created_by_user_id=staff_user.id,
    )
    db_session.add(ann)
    db_session.flush()

    assert client.get("/api/v1/administration/announcements/active?cohort=staff").status_code == 401
    assert client.get("/api/v1/administration/announcements/active?cohort=staff", headers=c_hdr).status_code == 403
    assert client.get("/api/v1/administration/announcements/active?cohort=staff", headers=s_hdr).status_code == 200

    # Non-staff cannot spoof complainant_user_id on POST /complaints
    spoof_cmp = client.post(
        "/api/v1/administration/complaints",
        headers=o_hdr,
        json={
            "complainant_user_id": str(c_user.id),
            "respondent_user_id": str(pro_user.id),
            "complaint_category": "service_quality",
            "description": "Spoofed complainant attempt over 20 chars.",
        },
    )
    assert spoof_cmp.status_code == 403

    # Cancelled session join-token rejected (403)
    svc = ProfessionalService(
        professional_profile_id=prof.id,
        title="Consult",
        description="Consult",
        service_type="individual",
        duration_minutes=60,
        price=Decimal("3000.00"),
    )
    db_session.add(svc)
    db_session.flush()
    bkg = Booking(
        booking_reference=f"BKG-{uuid.uuid4().hex[:8].upper()}",
        client_user_id=c_user.id,
        professional_profile_id=prof.id,
        service_id=svc.id,
        start_time=datetime.now(timezone.utc) + timedelta(hours=1),
        end_time=datetime.now(timezone.utc) + timedelta(hours=2),
        price_snapshot=Decimal("3000.00"),
        currency_snapshot="KES",
        booking_type="direct_booking",
        status="cancelled",
    )
    db_session.add(bkg)
    db_session.flush()
    sess_cancelled = SessionModel(
        booking_id=bkg.id,
        professional_user_id=pro_user.id,
        client_user_id=c_user.id,
        session_status="cancelled",
    )
    db_session.add(sess_cancelled)
    db_session.flush()
    assert client.post(f"/api/v1/sessions/{sess_cancelled.id}/join-token", headers=c_hdr).status_code == 403
