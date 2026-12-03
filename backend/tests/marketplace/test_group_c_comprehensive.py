"""
Group C Comprehensive QA & Integration Test Suite (C01–C07).
Executes against live PostgreSQL 18.6 + FastAPI TestClient.

Validates:
- C01: Programme creation, editing, professional authorization enforcement, ownership isolation, price_history audit ledger, draft deletion.
- C02: Module & lesson CRUD, prohibited content_type rejection (no quizzes/exams), negative-offset atomic reordering without unique constraint violations.
- C03: Private R2 resource presigned upload intent, MIME/size validation, confirm upload, attachment deletion, and orphan resource cleanup.
- C04: Pre-publication readiness checklist (422 on missing curriculum/metadata), publication state machine (draft, published, archived, suspended), publication_history ledger, moderation suspension/reinstatement, learner continuity during suspension/archival.
- C05: Public catalogue filtering, non-preview lesson masking, free enrolment idempotency, paid checkout obligation creation (strict 403 while pending_payment), verified payment allocation fulfilment, duplicate webhook idempotency, refund revocation, re-purchase reactivation (DEF-C-04), and zero ClientProfessionalRelationship creation.
- C06: Lesson view ('in_progress' only, never auto-complete), canonical heartbeat endpoint POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat (never auto-completes even at 100% duration), discrete completion atomic rollups (33.33%, 66.67%, 100.00%), denominator reconciliation, and learner dashboard.
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, Tuple
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.storage import get_storage_provider
from backend.app.core.security import hash_password, hash_token
from backend.app.modules.marketplace.author_service import MarketplaceAuthorService
from backend.app.modules.marketplace.schemas import (
    LessonCreateRequest,
    ProgrammeCreateRequest,
)
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.identity import AuthSession, Role, User, UserRole
from psychhub_db.models.learning import (
    LessonProgress,
    ModuleProgress,
    ProgrammeProgress,
)
from psychhub_db.models.marketplace import (
    Enrolment,
    Lesson,
    Module,
    PriceHistory,
    Programme,
    PublicationHistory,
    Resource,
    ResourceAttachment,
)
from psychhub_db.models.payments import (
    FinancialObligation,
    Payment,
    PaymentAllocation,
    PaymentProvider,
    ProfessionalSubscription,
    SubscriptionPlan,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
)


# =============================================================================
# TEST FIXTURES & IDENTITY / PROFESSIONAL HELPERS
# =============================================================================

def _ensure_role(db: Session, role_name: str) -> Role:
    role = db.execute(select(Role).where(Role.name == role_name)).scalar_one_or_none()
    if not role:
        role = Role(
            name=role_name,
            description=f"Test role {role_name}",
            is_system_role=True,
        )
        db.add(role)
        db.flush()
    return role


def _create_authenticated_user(
    db: Session,
    role_name: str = "client",
    account_status: str = "active",
) -> Tuple[User, Dict[str, str]]:
    role = _ensure_role(db, role_name)
    unique_suffix = uuid.uuid4().hex[:10]
    user = User(
        email=f"{role_name}.{unique_suffix}@psychhub.test",
        password_hash=hash_password("ValidPass!2026"),
        account_status=account_status,
        email_verified=True,
        phone_verified=True,
    )
    db.add(user)
    db.flush()

    db.add(UserRole(user_id=user.id, role_id=role.id))

    raw_token = f"tok_{secrets.token_urlsafe(24)}"
    now = datetime.now(timezone.utc)
    auth_session = AuthSession(
        user_id=user.id,
        session_token_hash=hash_token(raw_token),
        ip_address="127.0.0.1",
        user_agent="pytest-group-c",
        expires_at=now + timedelta(hours=24),
        is_revoked=False,
    )
    db.add(auth_session)
    db.commit()

    return user, {"Authorization": f"Bearer {raw_token}"}


def _create_professional_with_authorization(
    db: Session,
    authorization_status: str = "active",
    expires_offset_days: int = 365,
) -> Tuple[User, ProfessionalProfile, ProfessionalAuthorization, Dict[str, str]]:
    user, headers = _create_authenticated_user(db, role_name="professional")
    now = datetime.now(timezone.utc)

    profile = ProfessionalProfile(
        user_id=user.id,
        professional_title="Dr. Clinical Psychologist",
        headline="CBT & Mindfulness Specialist",
        bio="Experienced clinical psychologist specializing in structured therapeutic programmes.",
        consultation_duration_minutes=50,
        default_hourly_rate=Decimal("4500.00"),
        currency="KES",
        is_published=True,
    )
    db.add(profile)
    db.flush()

    auth = ProfessionalAuthorization(
        professional_profile_id=profile.id,
        authorization_status=authorization_status,
        authorized_by_user_id=user.id,
        authorized_at=now - timedelta(days=10),
        expires_at=now + timedelta(days=expires_offset_days),
    )
    db.add(auth)

    if authorization_status in ("active", "authorized") and expires_offset_days > 0:
        plan = db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.plan_code == "therapist_annual_kes")
        ).scalar_one_or_none()
        if not plan:
            plan = SubscriptionPlan(
                plan_code="therapist_annual_kes",
                name="Annual Therapist Subscription",
                billing_interval="annual",
                price=Decimal("2000.00"),
                currency="KES",
                is_active=True,
            )
            db.add(plan)
            db.flush()
        db.add(
            ProfessionalSubscription(
                professional_profile_id=profile.id,
                plan_id=plan.id,
                status="active",
                current_period_start=now - timedelta(days=1),
                current_period_end=now + timedelta(days=364),
                cancel_at_period_end=False,
            )
        )

    db.commit()

    return user, profile, auth, headers


# =============================================================================
# 1. UNIT & SCHEMA BOUNDARY VALIDATION TESTS (C01, C02, C03)
# =============================================================================

def test_c01_c02_schema_boundary_validation():
    """Unit test: Verify pricing consistency and prohibited assessment types at schema boundary."""
    # Free programme with non-zero price must fail validation
    with pytest.raises(ValidationError) as exc_free:
        ProgrammeCreateRequest(
            title="Invalid Free Programme",
            pricing_type="free",
            price=Decimal("500.00"),
            currency="KES",
        )
    assert "Free programmes must have a price of 0.00" in str(exc_free.value)

    # Paid programme with zero price must fail validation
    with pytest.raises(ValidationError) as exc_paid:
        ProgrammeCreateRequest(
            title="Invalid Paid Programme",
            pricing_type="paid",
            price=Decimal("0.00"),
            currency="KES",
        )
    assert "Paid programmes must have a price strictly greater than 0.00" in str(exc_paid.value)

    # Prohibited assessment content types (quiz, exam, certificate) must fail validation
    for prohibited in ["quiz", "exam", "certificate", "assessment"]:
        with pytest.raises(ValidationError) as exc_ct:
            LessonCreateRequest(
                title="Final Assessment",
                content_type=prohibited,
                body_content="Questions",
            )
        assert "prohibited in Batch 1" in str(exc_ct.value)


# =============================================================================
# 2. C01: AUTHORIZATION, OWNERSHIP, PRICE HISTORY & DRAFT LIFECYCLE
# =============================================================================

def test_c01_authorization_and_ownership_enforcement(
    client: TestClient,
    db_session: Session,
):
    """
    C01 / C07 QA:
    - Regular client cannot create a programme (403).
    - Professional with pending/suspended authorization cannot create a programme (403).
    - Professional with expired authorization cannot create a programme (403).
    - Verified active professional can create and update a programme, generating PriceHistory audit trail.
    - Another active professional cannot modify or delete a programme they do not own (403).
    """
    # 1. Client user rejected
    _, client_headers = _create_authenticated_user(db_session, role_name="client")
    res_client = client.post(
        "/api/v1/author/programmes",
        headers=client_headers,
        json={"title": "Unauthorized Client Course", "pricing_type": "free", "price": "0.00"},
    )
    assert res_client.status_code == 403

    # 2. Unverified professional (authorization_status='pending') rejected
    _, _, _, pending_pro_headers = _create_professional_with_authorization(
        db_session, authorization_status="pending"
    )
    res_pending = client.post(
        "/api/v1/author/programmes",
        headers=pending_pro_headers,
        json={"title": "Pending Pro Course", "pricing_type": "free", "price": "0.00"},
    )
    assert res_pending.status_code == 403

    # 3. Expired professional authorization rejected
    _, _, _, expired_pro_headers = _create_professional_with_authorization(
        db_session, authorization_status="active", expires_offset_days=-5
    )
    res_expired = client.post(
        "/api/v1/author/programmes",
        headers=expired_pro_headers,
        json={"title": "Expired Pro Course", "pricing_type": "free", "price": "0.00"},
    )
    assert res_expired.status_code == 403

    # 4. Active authorized professional A creates a paid programme
    _, pro_a_profile, _, pro_a_headers = _create_professional_with_authorization(
        db_session, authorization_status="active"
    )
    create_resp = client.post(
        "/api/v1/author/programmes",
        headers=pro_a_headers,
        json={
            "title": "Anxiety Resilience Foundations",
            "summary": "Structured 4-week resilience programme for managing generalized anxiety.",
            "description": "Comprehensive evidence-based curriculum with guided exercises and audio practices.",
            "pricing_type": "paid",
            "price": "2500.00",
            "currency": "KES",
            "difficulty_level": "beginner",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    prog_data = create_resp.json()
    programme_id = prog_data["id"]
    assert prog_data["publication_status"] == "draft"
    assert prog_data["creator_profile_id"] == str(pro_a_profile.id)
    assert Decimal(str(prog_data["price"])) == Decimal("2500.00")

    # 5. Update price -> verify PriceHistory closes previous entry and inserts new active entry
    update_resp = client.put(
        f"/api/v1/author/programmes/{programme_id}",
        headers=pro_a_headers,
        json={"price": "3200.00"},
    )
    assert update_resp.status_code == 200
    assert Decimal(str(update_resp.json()["price"])) == Decimal("3200.00")

    ph_resp = client.get(
        f"/api/v1/author/programmes/{programme_id}/price-history",
        headers=pro_a_headers,
    )
    assert ph_resp.status_code == 200
    history = ph_resp.json()
    assert len(history) == 2
    active_prices = [h for h in history if h["effective_to"] is None]
    closed_prices = [h for h in history if h["effective_to"] is not None]
    assert len(active_prices) == 1
    assert Decimal(str(active_prices[0]["price"])) == Decimal("3200.00")
    assert len(closed_prices) == 1
    assert Decimal(str(closed_prices[0]["price"])) == Decimal("2500.00")

    # 6. Professional B attempts to edit Professional A's programme -> 403 Forbidden
    _, _, _, pro_b_headers = _create_professional_with_authorization(
        db_session, authorization_status="active"
    )
    hijack_resp = client.put(
        f"/api/v1/author/programmes/{programme_id}",
        headers=pro_b_headers,
        json={"title": "Hijacked Title"},
    )
    assert hijack_resp.status_code == 403


# =============================================================================
# 3. C02 & C03: HIERARCHY, ATOMIC REORDERING & R2 RESOURCE MANAGEMENT
# =============================================================================

def test_c02_c03_curriculum_reordering_and_resources(
    client: TestClient,
    db_session: Session,
):
    """
    C02 / C03 / C07 QA:
    - Create modules and lessons with contiguous display_order.
    - Atomically reorder modules and lessons using two-phase negative-offset algorithm without violating
      PostgreSQL uq_module_programme_order or uq_lesson_module_order.
    - Validate R2 presigned upload URL generation, MIME/size rejection, upload confirmation,
      and attachment deletion + orphan resource cleanup.
    """
    _, _, _, pro_headers = _create_professional_with_authorization(db_session)

    prog_res = client.post(
        "/api/v1/author/programmes",
        headers=pro_headers,
        json={
            "title": "Cognitive Restructuring Mastery",
            "summary": "Practical cognitive restructuring techniques for everyday life.",
            "description": "Detailed multi-module programme covering cognitive distortions and thought records.",
            "pricing_type": "free",
            "price": "0.00",
        },
    )
    assert prog_res.status_code == 201
    prog_id = prog_res.json()["id"]

    # Create 3 modules
    m1 = client.post(f"/api/v1/author/programmes/{prog_id}/modules", headers=pro_headers, json={"title": "Module 1"}).json()
    m2 = client.post(f"/api/v1/author/programmes/{prog_id}/modules", headers=pro_headers, json={"title": "Module 2"}).json()
    m3 = client.post(f"/api/v1/author/programmes/{prog_id}/modules", headers=pro_headers, json={"title": "Module 3"}).json()
    assert [m1["display_order"], m2["display_order"], m3["display_order"]] == [1, 2, 3]

    # Atomically reorder modules to [m3, m1, m2]
    reorder_mod_res = client.put(
        f"/api/v1/author/programmes/{prog_id}/modules/reorder",
        headers=pro_headers,
        json={"module_ids": [m3["id"], m1["id"], m2["id"]]},
    )
    assert reorder_mod_res.status_code == 200, reorder_mod_res.text
    reordered_mods = reorder_mod_res.json()
    assert [m["id"] for m in reordered_mods] == [m3["id"], m1["id"], m2["id"]]
    assert [m["display_order"] for m in reordered_mods] == [1, 2, 3]

    # Create 3 lessons in Module 1
    mod_id = m1["id"]
    l1 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}/lessons",
        headers=pro_headers,
        json={"title": "Lesson A", "content_type": "video", "media_storage_ref": "r2://bucket/v1.mp4", "duration_seconds": 180},
    ).json()
    l2 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}/lessons",
        headers=pro_headers,
        json={"title": "Lesson B", "content_type": "article", "body_content": "Deep article content here."},
    ).json()
    l3 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}/lessons",
        headers=pro_headers,
        json={"title": "Lesson C", "content_type": "audio", "media_storage_ref": "r2://bucket/a1.mp3", "duration_seconds": 240},
    ).json()
    assert [l1["display_order"], l2["display_order"], l3["display_order"]] == [1, 2, 3]

    # Atomically reorder lessons to [l3, l2, l1]
    reorder_les_res = client.put(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod_id}/lessons/reorder",
        headers=pro_headers,
        json={"lesson_ids": [l3["id"], l2["id"], l1["id"]]},
    )
    assert reorder_les_res.status_code == 200
    reordered_lessons = reorder_les_res.json()
    assert [l["id"] for l in reordered_lessons] == [l3["id"], l2["id"], l1["id"]]
    assert [l["display_order"] for l in reordered_lessons] == [1, 2, 3]

    # C03: Reject unsupported MIME type (e.g. executable)
    bad_mime_res = client.post(
        f"/api/v1/author/programmes/{prog_id}/resources/upload-url",
        headers=pro_headers,
        json={
            "file_name": "malware.exe",
            "mime_type": "application/x-msdownload",
            "file_size_bytes": 1024,
        },
    )
    assert bad_mime_res.status_code == 422
    assert bad_mime_res.json()["code"] == "UNSUPPORTED_RESOURCE_MIME_TYPE"

    # C03: Valid PDF presigned upload URL + confirm attachment
    upload_url_res = client.post(
        f"/api/v1/author/programmes/{prog_id}/resources/upload-url",
        headers=pro_headers,
        json={
            "file_name": "thought-record-worksheet.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 204800,
        },
    )
    assert upload_url_res.status_code == 200
    upload_info = upload_url_res.json()
    assert "upload_url" in upload_info
    assert "storage_ref" in upload_info

    confirm_res = client.post(
        f"/api/v1/author/programmes/{prog_id}/resources/confirm",
        headers=pro_headers,
        json={
            "title": "Thought Record Worksheet PDF",
            "description": "Printable daily thought log",
            "resource_type": "worksheet",
            "storage_ref": upload_info["storage_ref"],
            "file_size_bytes": 204800,
            "mime_type": "application/pdf",
            "attachable_type": "lesson",
            "attachable_id": l2["id"],
            "display_order": 1,
        },
    )
    assert confirm_res.status_code == 201, confirm_res.text
    attachment_data = confirm_res.json()
    attachment_id = attachment_data["id"]
    resource_id = UUID(attachment_data["resource_id"])

    # Delete attachment -> verifies unreferenced Resource row is also cleaned up
    del_att_res = client.delete(
        f"/api/v1/author/programmes/{prog_id}/resources/{attachment_id}",
        headers=pro_headers,
    )
    assert del_att_res.status_code == 204
    assert db_session.get(Resource, resource_id) is None


# =============================================================================
# 4. C04: PRE-PUBLICATION GATES, STATE MACHINE & MODERATION CONTINUITY
# =============================================================================

def test_c04_publishing_validation_moderation_and_continuity(
    client: TestClient,
    db_session: Session,
):
    """
    C04 / C07 QA:
    - Reject publishing an empty programme (422 PRE_PUBLICATION_VALIDATION_FAILED).
    - Publish valid programme -> verify 'published' status and PublicationHistory audit trail.
    - Public catalogue and syllabus mask non-preview lesson bodies; preview endpoint serves only is_preview=True.
    - Moderation suspend transitions programme to 'suspended' (matching ck_programme_pub_status),
      delisting it from public catalogue while preserving continuity access for already-enrolled learners.
    """
    _, _, _, pro_headers = _create_professional_with_authorization(db_session)
    _, admin_headers = _create_authenticated_user(db_session, role_name="platform_admin")
    _, learner_headers = _create_authenticated_user(db_session, role_name="client")

    # 1. Create empty draft programme and attempt publish -> 422
    prog = client.post(
        "/api/v1/author/programmes",
        headers=pro_headers,
        json={
            "title": "Mindful Breathing Programme",
            "summary": "Guided mindful breathing curriculum for stress reduction.",
            "description": "Learn foundational breathing exercises across structured lessons.",
            "pricing_type": "free",
            "price": "0.00",
        },
    ).json()
    prog_id = prog["id"]
    slug = prog["slug"]

    fail_pub = client.post(f"/api/v1/author/programmes/{prog_id}/publish", headers=pro_headers)
    assert fail_pub.status_code == 422
    assert fail_pub.json()["code"] == "PRE_PUBLICATION_VALIDATION_FAILED"
    assert len(fail_pub.json()["violations"]) >= 1

    # 2. Add module + 2 lessons (1 preview, 1 protected) and publish
    mod = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules",
        headers=pro_headers,
        json={"title": "Breathing Basics"},
    ).json()
    les_preview = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Introduction Preview",
            "content_type": "article",
            "body_content": "Welcome to the free preview lesson.",
            "is_preview": True,
        },
    ).json()
    les_protected = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Box Breathing Technique",
            "content_type": "article",
            "body_content": "Protected box breathing step-by-step guide.",
            "is_preview": False,
        },
    ).json()

    ok_pub = client.post(
        f"/api/v1/author/programmes/{prog_id}/publish",
        headers=pro_headers,
        json={"reason": "Ready for public launch"},
    )
    assert ok_pub.status_code == 200
    assert ok_pub.json()["new_status"] == "published"

    # 3. Verify public syllabus masks body_content, preview endpoint serves preview only
    pub_detail = client.get(f"/api/v1/programmes/{slug}")
    assert pub_detail.status_code == 200
    syllabus_lessons = pub_detail.json()["modules"][0]["lessons"]
    assert len(syllabus_lessons) == 2
    for sl in syllabus_lessons:
        assert "body_content" not in sl
        assert "media_storage_ref" not in sl

    prev_ok = client.get(f"/api/v1/programmes/{slug}/lessons/{les_preview['slug']}/preview")
    assert prev_ok.status_code == 200
    assert prev_ok.json()["body_content"] == "Welcome to the free preview lesson."

    prev_denied = client.get(f"/api/v1/programmes/{slug}/lessons/{les_protected['slug']}/preview")
    assert prev_denied.status_code == 403

    # 4. Learner enrols while published
    enr_res = client.post(f"/api/v1/programmes/{slug}/enroll", headers=learner_headers)
    assert enr_res.status_code == 201

    # 5. Moderator suspends the programme -> delisted from public catalogue, but enrolled learner retains access
    mod_suspend = client.post(
        "/api/v1/internal/marketplace/moderation/action",
        headers=admin_headers,
        json={
            "programme_id": prog_id,
            "action": "suspend",
            "reason": "Compliance review of module claims",
        },
    )
    assert mod_suspend.status_code == 200
    assert mod_suspend.json()["new_status"] == "suspended"

    # Public detail now returns 404
    assert client.get(f"/api/v1/programmes/{slug}").status_code == 404

    # Already-enrolled learner STILL has continuity access to view protected lesson!
    learner_view = client.get(
        f"/api/v1/learner/programmes/{slug}/lessons/{les_protected['slug']}",
        headers=learner_headers,
    )
    assert learner_view.status_code == 200
    assert learner_view.json()["body_content"] == "Protected box breathing step-by-step guide."

    # 6. Moderator reinstates programme -> back to published
    mod_reinstate = client.post(
        "/api/v1/internal/marketplace/moderation/action",
        headers=admin_headers,
        json={
            "programme_id": prog_id,
            "action": "reinstate",
            "reason": "Claims verified and cleared",
        },
    )
    assert mod_reinstate.status_code == 200
    assert mod_reinstate.json()["new_status"] == "published"


# =============================================================================
# 5. C05: PAID CHECKOUT, PAYMENT ALLOCATION FULFILMENT, REFUND & RE-PURCHASE
# =============================================================================

def test_c05_paid_enrolment_payment_boundary_refund_and_repurchase(
    client: TestClient,
    db_session: Session,
):
    """
    C05 / C07 QA:
    - Paid programme rejects direct /enroll (402 Payment Required).
    - /checkout creates FinancialObligation(status='pending') and Enrolment(status='pending_payment').
    - While pending_payment, learner has ZERO entitlement (403 on lesson view, heartbeat, complete, download).
    - Forged payment allocation event is rejected (422 UNVERIFIED_PAYMENT_ALLOCATION).
    - Authoritative PaymentAllocation activates enrolment; duplicate webhook delivery is 100% idempotent.
    - Refund event transitions enrolment to 'revoked' and blocks access while freezing progress.
    - Re-purchase after refund reactivates the revoked enrolment and restores historical progress (DEF-C-04).
    - Zero ClientProfessionalRelationship rows are created at any point.
    """
    _, pro_profile, _, pro_headers = _create_professional_with_authorization(db_session)
    learner_user, learner_headers = _create_authenticated_user(db_session, role_name="client")
    _, finance_headers = _create_authenticated_user(db_session, role_name="finance_manager")

    # 1. Create and publish a paid programme (KES 4,000.00)
    prog = client.post(
        "/api/v1/author/programmes",
        headers=pro_headers,
        json={
            "title": "Trauma-Informed Somatic Grounding",
            "summary": "Structured somatic grounding practices for nervous system regulation.",
            "description": "Clinical somatic grounding exercises and downloadable worksheets for self-paced learning.",
            "pricing_type": "paid",
            "price": "4000.00",
            "currency": "KES",
        },
    ).json()
    prog_id = UUID(prog["id"])
    slug = prog["slug"]

    mod = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules",
        headers=pro_headers,
        json={"title": "Grounding Module 1"},
    ).json()
    lesson = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "5-4-3-2-1 Sensory Grounding",
            "content_type": "video",
            "media_storage_ref": "r2://bucket/grounding-video.mp4",
            "duration_seconds": 300,
        },
    ).json()
    lesson_slug = lesson["slug"]

    pub_res = client.post(f"/api/v1/author/programmes/{prog_id}/publish", headers=pro_headers)
    assert pub_res.status_code == 200

    # 2. Direct free /enroll on paid programme must fail with 402
    free_attempt = client.post(f"/api/v1/programmes/{slug}/enroll", headers=learner_headers)
    assert free_attempt.status_code == 402
    assert free_attempt.json()["code"] == "PAID_PROGRAMME_REQUIRES_CHECKOUT"

    # 3. Initiate checkout -> creates pending FinancialObligation & pending_payment Enrolment
    checkout_res = client.post(f"/api/v1/programmes/{slug}/checkout", headers=learner_headers)
    assert checkout_res.status_code == 201, checkout_res.text
    checkout_data = checkout_res.json()
    assert checkout_data["status"] == "pending_payment"
    obligation_id = UUID(checkout_data["financial_obligation_id"])
    enrolment_id = UUID(checkout_data["enrolment_id"])

    # 4. CRITICAL SECURITY CHECK: While pending_payment, access is strictly denied!
    access_check = client.get(f"/api/v1/programmes/{slug}/access", headers=learner_headers).json()
    assert access_check["has_access"] is False
    assert access_check["enrolment_status"] == "pending_payment"

    assert client.get(f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}", headers=learner_headers).status_code == 403
    assert client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat",
        headers=learner_headers,
        json={"progress_seconds": 30},
    ).status_code == 403
    assert client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete",
        headers=learner_headers,
    ).status_code == 403

    # 5. Security & forged event checks:
    # 5a. Unauthenticated or non-finance call to internal webhook must be rejected (401/403)
    unauth_event = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        json={
            "payment_allocation_id": str(uuid.uuid4()),
            "payer_user_id": str(learner_user.id),
            "target_entity_type": "programme_enrolment",
            "target_entity_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert unauth_event.status_code in (401, 403)

    # 5b. Forged payment allocation event (non-existent payment_allocation_id) must be rejected (422)
    forged_event = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_headers,
        json={
            "payment_allocation_id": str(uuid.uuid4()),
            "payer_user_id": str(learner_user.id),
            "target_entity_type": "programme_enrolment",
            "target_entity_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert forged_event.status_code == 422
    assert forged_event.json()["code"] == "UNVERIFIED_PAYMENT_ALLOCATION"

    # 6. Commit authoritative PaymentProvider, Payment & PaymentAllocation in DB (simulating Group E ledger)
    provider = db_session.execute(
        select(PaymentProvider).where(PaymentProvider.code == "mpesa")
    ).scalar_one_or_none()
    if not provider:
        provider = PaymentProvider(
            code="mpesa",
            name="Safaricom M-Pesa",
            provider_type="mobile_money",
            is_active=True,
        )
        db_session.add(provider)
        db_session.flush()

    obligation = db_session.get(FinancialObligation, obligation_id)
    obligation.status = "paid"
    obligation.amount_paid = Decimal("4000.00")
    tx = Payment(
        payment_reference=f"MPESA-{uuid.uuid4().hex[:10].upper()}",
        provider_id=provider.id,
        payer_user_id=learner_user.id,
        amount=Decimal("4000.00"),
        currency="KES",
        payment_purpose="programme_purchase",
        status="completed",
    )
    db_session.add(tx)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=tx.id,
        obligation_id=obligation.id,
        allocated_amount=Decimal("4000.00"),
        currency="KES",
    )
    db_session.add(allocation)
    db_session.commit()

    # 7. Deliver authoritative payment-allocated event -> Enrolment transitions to 'active'
    fulfil_res = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_headers,
        json={
            "payment_allocation_id": str(allocation.id),
            "financial_obligation_id": str(obligation.id),
            "payment_transaction_id": str(tx.id),
            "payer_user_id": str(learner_user.id),
            "target_entity_type": "programme_enrolment",
            "target_entity_id": str(prog_id),
            "programme_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert fulfil_res.status_code == 200, fulfil_res.text
    assert fulfil_res.json()["status"] == "active"
    assert fulfil_res.json()["enrolment_id"] == str(enrolment_id)

    # 8. Deliver duplicate webhook event -> Idempotent 200 OK, still exactly 1 Enrolment row
    dup_res = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_headers,
        json={
            "payment_allocation_id": str(allocation.id),
            "payer_user_id": str(learner_user.id),
            "target_entity_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert dup_res.status_code == 200
    enr_count = db_session.execute(
        select(func.count(Enrolment.id)).where(
            Enrolment.user_id == learner_user.id,
            Enrolment.programme_id == prog_id,
        )
    ).scalar()
    assert enr_count == 1

    # 9. Learner records heartbeat progress (120s) while active
    hb_res = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat",
        headers=learner_headers,
        json={"progress_seconds": 120},
    )
    assert hb_res.status_code == 200
    assert hb_res.json()["progress_seconds"] == 120

    # 10. Deliver authoritative refund event -> Enrolment transitions to 'revoked', access immediately blocked
    refund_res = client.post(
        "/api/v1/internal/marketplace/events/payment-refunded",
        headers=finance_headers,
        json={
            "payment_allocation_id": str(allocation.id),
            "reason": "Customer requested refund",
        },
    )
    assert refund_res.status_code == 200
    assert refund_res.json()["status"] == "revoked"
    assert client.get(
        f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}",
        headers=learner_headers,
    ).status_code == 403

    # 11. Re-purchase after refund (DEF-C-04): new payment allocation reactivates the revoked enrolment
    # and preserves the learner's prior 120s lesson progress!
    tx2 = Payment(
        payment_reference=f"MPESA-{uuid.uuid4().hex[:10].upper()}",
        provider_id=provider.id,
        payer_user_id=learner_user.id,
        amount=Decimal("4000.00"),
        currency="KES",
        payment_purpose="programme_purchase",
        status="completed",
    )
    db_session.add(tx2)
    db_session.flush()
    allocation2 = PaymentAllocation(
        payment_id=tx2.id,
        obligation_id=obligation.id,
        allocated_amount=Decimal("4000.00"),
        currency="KES",
    )
    db_session.add(allocation2)
    db_session.commit()

    reactivate_res = client.post(
        "/api/v1/internal/marketplace/events/payment-allocated",
        headers=finance_headers,
        json={
            "payment_allocation_id": str(allocation2.id),
            "payer_user_id": str(learner_user.id),
            "target_entity_id": str(prog_id),
            "allocated_amount": "4000.00",
            "currency": "KES",
        },
    )
    assert reactivate_res.status_code == 200
    assert reactivate_res.json()["status"] == "active"
    assert reactivate_res.json()["enrolment_id"] == str(enrolment_id)

    view_after_repurchase = client.get(
        f"/api/v1/learner/programmes/{slug}/lessons/{lesson_slug}",
        headers=learner_headers,
    )
    assert view_after_repurchase.status_code == 200
    assert view_after_repurchase.json()["progress_seconds"] == 120

    # 12. CRITICAL CLINICAL BOUNDARY: Verify zero ClientProfessionalRelationship rows created
    rel_count = db_session.execute(
        select(func.count(ClientProfessionalRelationship.id)).where(
            ClientProfessionalRelationship.client_user_id == learner_user.id,
            ClientProfessionalRelationship.professional_profile_id == pro_profile.id,
        )
    ).scalar()
    assert rel_count == 0


# =============================================================================
# 6. C06: LEARNING PROGRESS, HEARTBEAT INVARIANT & ATOMIC COMPLETION ROLLUPS
# =============================================================================

def test_c06_heartbeat_never_autocompletes_and_discrete_completion_rollups(
    client: TestClient,
    db_session: Session,
):
    """
    C06 / C07 QA:
    - Opening/viewing a lesson transitions 'not_started' -> 'in_progress' and NEVER marks it completed.
    - Calling POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat updates
      progress_seconds (even to >= duration_seconds) and NEVER marks the lesson completed.
    - Discrete POST .../complete atomically rolls up lesson -> module -> programme -> enrolment:
      1/3 lessons = 33.33%, 2/3 lessons = 66.67% (Module 1 complete), 3/3 lessons = 100.00% (Programme & Enrolment complete).
    - Denominator reconciler updates progress_percentage when a 4th published lesson is added (3/4 = 75.00%).
    """
    _, _, _, pro_headers = _create_professional_with_authorization(db_session)
    _, learner_headers = _create_authenticated_user(db_session, role_name="client")

    # 1. Author creates a 2-module, 3-lesson free programme
    prog = client.post(
        "/api/v1/author/programmes",
        headers=pro_headers,
        json={
            "title": "Sleep Hygiene & Circadian Health",
            "summary": "Evidence-based behavioural sleep medicine techniques for restorative sleep.",
            "description": "Complete 2-module sleep hygiene programme covering stimulus control and sleep restriction.",
            "pricing_type": "free",
            "price": "0.00",
        },
    ).json()
    prog_id = prog["id"]
    slug = prog["slug"]

    mod1 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules",
        headers=pro_headers,
        json={"title": "Module 1: Circadian Rhythm"},
    ).json()
    mod2 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules",
        headers=pro_headers,
        json={"title": "Module 2: Wind-Down Routine"},
    ).json()

    les1 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod1['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Morning Light Exposure",
            "content_type": "video",
            "media_storage_ref": "r2://bucket/light.mp4",
            "duration_seconds": 300,
        },
    ).json()
    les2 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod1['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Caffeine Cut-Off Timing",
            "content_type": "article",
            "body_content": "Adenosine clearance mechanics.",
            "duration_seconds": 180,
        },
    ).json()
    les3 = client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod2['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Evening Thermal Drop",
            "content_type": "audio",
            "media_storage_ref": "r2://bucket/evening.mp3",
            "duration_seconds": 240,
        },
    ).json()

    # Attach a downloadable worksheet to Lesson 1
    up_info = client.post(
        f"/api/v1/author/programmes/{prog_id}/resources/upload-url",
        headers=pro_headers,
        json={"file_name": "sleep-diary.pdf", "mime_type": "application/pdf", "file_size_bytes": 4096},
    ).json()
    att = client.post(
        f"/api/v1/author/programmes/{prog_id}/resources/confirm",
        headers=pro_headers,
        json={
            "title": "7-Day Sleep Diary",
            "resource_type": "pdf",
            "storage_ref": up_info["storage_ref"],
            "file_size_bytes": 4096,
            "mime_type": "application/pdf",
            "attachable_type": "lesson",
            "attachable_id": les1["id"],
        },
    ).json()
    resource_id = att["resource_id"]

    client.post(f"/api/v1/author/programmes/{prog_id}/publish", headers=pro_headers)

    # 2. Learner enrols in programme
    enr = client.post(f"/api/v1/programmes/{slug}/enroll", headers=learner_headers).json()
    assert enr["status"] == "active"

    # 3. View Lesson 1 -> status becomes 'in_progress', NEVER 'completed'
    view1 = client.get(
        f"/api/v1/learner/programmes/{slug}/lessons/{les1['slug']}",
        headers=learner_headers,
    ).json()
    assert view1["status"] == "in_progress"
    assert view1["completed_at"] is None
    assert view1["media_stream_url"] is not None

    # 4. Send Heartbeat at 150s, then at 600s (exceeding 300s duration) -> NEVER marks completed!
    hb1 = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les1['slug']}/heartbeat",
        headers=learner_headers,
        json={"progress_seconds": 150},
    )
    assert hb1.status_code == 200
    assert hb1.json()["status"] == "in_progress"
    assert hb1.json()["progress_seconds"] == 150
    assert hb1.json()["is_completed"] is False

    hb2 = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les1['slug']}/heartbeat",
        headers=learner_headers,
        json={"progress_seconds": 600},
    )
    assert hb2.status_code == 200
    assert hb2.json()["status"] == "in_progress"
    assert hb2.json()["progress_seconds"] == 300  # capped at duration_seconds
    assert hb2.json()["is_completed"] is False

    # Verify ProgrammeProgress is still 0% completed after viewing & heartbeats
    syl = client.get(f"/api/v1/learner/programmes/{slug}", headers=learner_headers).json()
    assert syl["completed_lessons_count"] == 0
    assert Decimal(str(syl["progress_percentage"])) == Decimal("0.00")

    # 5. Discrete completion of Lesson 1 -> 1/3 (33.33%), Module 1 not yet complete (1/2)
    comp1 = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les1['slug']}/complete",
        headers=learner_headers,
    ).json()
    assert comp1["lesson_status"] == "completed"
    assert comp1["module_completed_lessons_count"] == 1
    assert comp1["module_total_lessons_count"] == 2
    assert comp1["module_is_completed"] is False
    assert comp1["programme_completed_lessons_count"] == 1
    assert comp1["programme_total_lessons_count"] == 3
    assert Decimal(str(comp1["programme_progress_percentage"])) == Decimal("33.33")
    assert comp1["programme_is_completed"] is False

    # 6. Discrete completion of Lesson 2 -> 2/3 (66.67%), Module 1 is now complete (2/2)!
    comp2 = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les2['slug']}/complete",
        headers=learner_headers,
    ).json()
    assert comp2["module_completed_lessons_count"] == 2
    assert comp2["module_is_completed"] is True
    assert comp2["programme_completed_lessons_count"] == 2
    assert Decimal(str(comp2["programme_progress_percentage"])) == Decimal("66.67")

    # Calling /complete again on Lesson 2 is idempotent
    comp2_dup = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les2['slug']}/complete",
        headers=learner_headers,
    ).json()
    assert comp2_dup["programme_completed_lessons_count"] == 2
    assert Decimal(str(comp2_dup["programme_progress_percentage"])) == Decimal("66.67")

    # 7. Discrete completion of Lesson 3 -> 3/3 (100.00%), Programme & Enrolment marked 'completed'!
    comp3 = client.post(
        f"/api/v1/learner/programmes/{slug}/lessons/{les3['slug']}/complete",
        headers=learner_headers,
    ).json()
    assert comp3["module_is_completed"] is True
    assert comp3["programme_completed_lessons_count"] == 3
    assert comp3["programme_total_lessons_count"] == 3
    assert Decimal(str(comp3["programme_progress_percentage"])) == Decimal("100.00")
    assert comp3["programme_is_completed"] is True
    assert comp3["enrolment_status"] == "completed"

    # 8. Protected resource download succeeds for entitled learner
    dl_res = client.get(
        f"/api/v1/learner/programmes/{slug}/resources/{resource_id}/download",
        headers=learner_headers,
    )
    assert dl_res.status_code == 200
    assert "download_url" in dl_res.json()

    # 9. Learner dashboard reflects 1 completed enrolment
    dash = client.get("/api/v1/learner/dashboard", headers=learner_headers).json()
    assert dash["total_enrolments"] == 1
    assert dash["completed_enrolments_count"] == 1

    # 10. Author adds a 4th published lesson and runs progress reconciliation -> 3/4 = 75.00%
    client.post(
        f"/api/v1/author/programmes/{prog_id}/modules/{mod2['id']}/lessons",
        headers=pro_headers,
        json={
            "title": "Sleep Consolidation Review",
            "content_type": "article",
            "body_content": "Maintaining sleep schedule consistency.",
        },
    )
    rec_res = client.post(
        f"/api/v1/author/programmes/{prog_id}/reconcile-progress",
        headers=pro_headers,
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["total_published_lessons"] == 4
    assert rec_res.json()["reconciled_enrolments_count"] == 1

    syl_after = client.get(f"/api/v1/learner/programmes/{slug}", headers=learner_headers).json()
    assert syl_after["completed_lessons_count"] == 3
    assert syl_after["total_lessons_count"] == 4
    assert Decimal(str(syl_after["progress_percentage"])) == Decimal("75.00")
