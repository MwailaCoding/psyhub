"""Unit and Integration Test Suite for Milestone M2 (F02).

Content Moderation & Platform Governance (Features 11–15, R2):
- Feature 11: Content Moderation Queues (intake, case references, polymorphic targets, queue filtering)
- Feature 12: Moderation Assignment & Review (concurrency-safe claiming, attributable review actions, audit trails)
- Feature 13: Non-Destructive Programme Suspension (zero data erasure, curriculum hierarchy preservation, takedown alias)
- Feature 14: Decoupled Professional Practice Suspension (directory delisting while preserving learner account)
- Feature 15: Non-Clinical & Non-Financial Guardrails (APP-01 and APP-02 gate compliance, refund signal emission)
"""
from __future__ import annotations

from decimal import Decimal
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.auth.permissions import ROLE_PERMISSIONS_MAP
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.app.modules.administration.moderation_service import moderation_service
from backend.app.modules.administration.schemas import (
    ModerationActionCreateRequest,
    ModerationCaseCreateRequest,
    ProfessionalPracticeReinstateRequest,
    ProfessionalPracticeSuspensionRequest,
    ProgrammeReinstatementRequest,
    ProgrammeSuspensionRequest,
    ProgrammeTakedownRequest,
)
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    AdministrativeAction,
    ModerationAction,
    ModerationCase,
)
from psychhub_db.models.engagements import ClientProfessionalRelationship
from psychhub_db.models.finance import LedgerEntry, LedgerTransaction
from psychhub_db.models.identity import Role, User, UserRole
from psychhub_db.models.marketplace import (
    Lesson,
    Module,
    Programme,
    PublicationHistory,
    Resource,
)
from psychhub_db.models.payments import ProfessionalSubscription, SubscriptionPlan
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)


def _create_test_user(
    client: TestClient,
    db: Session,
    email_prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, str, Dict[str, str]]:
    """Helper to register, verify, assign roles, and log in a test user."""
    email = f"{email_prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke"
    password = "CorrectHorseBattery2026!#"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Test",
        last_name="Staffer",
        date_of_birth=date(1990, 1, 1),
    )
    IdentityService.verify_email(db, token)

    user.account_status = account_status
    db.flush()

    for role_name in roles:
        role_obj = IdentityService._ensure_role(db, role_name)
        existing_ur = db.execute(
            select(UserRole).where(UserRole.user_id == user.id, UserRole.role_id == role_obj.id)
        ).scalar_one_or_none()
        if not existing_ur:
            db.add(UserRole(user_id=user.id, role_id=role_obj.id, assigned_at=datetime.now(timezone.utc)))
    db.flush()

    login_res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    if login_res.status_code == 200:
        session_token = login_res.json()["session_token"]
        headers = {"Authorization": f"Bearer {session_token}"}
    else:
        headers = {}

    return user, email, headers


def _ensure_active_subscription(db: Session, profile_id: uuid.UUID) -> None:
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
    now = datetime.now(timezone.utc)
    db.add(
        ProfessionalSubscription(
            professional_profile_id=profile_id,
            plan_id=plan.id,
            status="active",
            current_period_start=now - timedelta(days=1),
            current_period_end=now + timedelta(days=364),
            cancel_at_period_end=False,
        )
    )
    db.flush()


def _create_test_programme(
    db: Session,
    creator_user: User,
    publication_status: str = "published",
    num_modules: int = 2,
    lessons_per_module: int = 2,
) -> Tuple[Programme, List[Module], List[Lesson]]:
    """Helper provisioning a multi-module, multi-lesson curriculum hierarchy."""
    now = datetime.now(timezone.utc)
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=creator_user.id,
        professional_title="Clinical Psychologist",
        headline="Curriculum Educator",
        bio="Licensed clinical educator.",
        default_hourly_rate=Decimal("4500.00"),
        is_published=True,
    )
    db.add(profile)
    db.flush()

    db.add(
        ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            authorization_status="authorized",
            authorized_by_user_id=creator_user.id,
            authorized_at=now - timedelta(days=5),
            expires_at=now + timedelta(days=365),
        )
    )
    _ensure_active_subscription(db, profile.id)

    programme = Programme(
        id=uuid.uuid4(),
        creator_profile_id=profile.id,
        slug=f"prog-{uuid.uuid4().hex[:8]}",
        title="Comprehensive CBT for Trauma Recovery",
        summary="Clinical cognitive behavioral therapy course.",
        description="Detailed evidence-based course curriculum.",
        pricing_type="paid",
        price=Decimal("15000.00"),
        currency="KES",
        difficulty_level="intermediate",
        publication_status=publication_status,
        published_at=datetime.now(timezone.utc) if publication_status == "published" else None,
    )
    db.add(programme)
    db.flush()

    modules: List[Module] = []
    lessons: List[Lesson] = []

    for m_idx in range(1, num_modules + 1):
        module = Module(
            id=uuid.uuid4(),
            programme_id=programme.id,
            title=f"Module {m_idx}: Core Methodology",
            description=f"Curriculum module description {m_idx}",
            display_order=m_idx,
            is_published=True,
        )
        db.add(module)
        db.flush()
        modules.append(module)

        for l_idx in range(1, lessons_per_module + 1):
            lesson = Lesson(
                id=uuid.uuid4(),
                module_id=module.id,
                title=f"Lesson {m_idx}.{l_idx}: Practical Skill",
                slug=f"lesson-{uuid.uuid4().hex[:8]}",
                content_type="video",
                body_content=f"Detailed clinical guide for lesson {m_idx}.{l_idx}.",
                display_order=l_idx,
                is_published=True,
            )
            db.add(lesson)
            db.flush()
            lessons.append(lesson)

    return programme, modules, lessons


def _create_test_professional(
    db: Session,
    user: User,
    is_published: bool = True,
    authorization_status: str = "authorized",
) -> Tuple[ProfessionalProfile, ProfessionalAuthorization]:
    """Helper provisioning a professional profile and authorization."""
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        professional_title="Senior Clinical Neuropsychologist",
        headline="Cognitive Rehabilitation Specialist",
        bio="Licensed specialist registered under KPA/KMPDC.",
        default_hourly_rate=Decimal("6000.00"),
        is_published=is_published,
    )
    db.add(profile)
    db.flush()

    auth = ProfessionalAuthorization(
        id=uuid.uuid4(),
        professional_profile_id=profile.id,
        authorization_status=authorization_status,
        authorized_by_user_id=user.id,
        expires_at=datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year + 1),
    )
    db.add(auth)
    db.add(
        ProfessionalService(
            id=uuid.uuid4(),
            professional_profile_id=profile.id,
            title="Clinical Neuropsychology Assessment",
            description="60-minute assessment consultation.",
            service_type="individual_therapy",
            duration_minutes=60,
            price=Decimal("6000.00"),
            currency="KES",
            is_active=True,
        )
    )
    _ensure_active_subscription(db, profile.id)

    return profile, auth


def _create_test_resource(db: Session) -> Resource:
    """Helper provisioning a downloadable clinical resource."""
    res = Resource(
        id=uuid.uuid4(),
        title="Diagnostic Assessment Checklist (DSM-5-TR)",
        description="Standardized psychological intake screening checklist.",
        resource_type="pdf",
        storage_ref="r2://psychhub-resources/cbt_intake_checklist.pdf",
        file_size_bytes=1048576,
        mime_type="application/pdf",
        created_at=datetime.now(timezone.utc),
    )
    db.add(res)
    db.flush()
    return res


# =============================================================================
# Feature 11: Content Moderation Queues
# =============================================================================

class TestF11ContentModerationQueues:
    """Verifies intake, reference generation, queue filtering, and entity verification."""

    def test_create_moderation_case_for_programme_success(
        self, client: TestClient, db_session: Session
    ):
        """Ingests a moderation case for a published programme, returning 201 and valid reference."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        res = client.post(
            "/api/v1/administration/moderation/cases",
            headers=mod_headers,
            json={
                "content_type": "programme",
                "content_id": str(programme.id),
                "reason": "Unsubstantiated neuro-enhancement claims violate evidence-based policy guidelines.",
            },
        )
        assert res.status_code == 201
        data = res.json()["data"]
        assert data["content_type"] == "programme"
        assert data["content_id"] == str(programme.id)
        assert data["status"] == "pending_review"
        assert data["case_reference"].startswith("MOD-")
        assert len(data["case_reference"]) >= 15

    def test_create_moderation_case_validates_target_existence(
        self, client: TestClient, db_session: Session
    ):
        """Attempting to flag non-existent entities returns 404 NotFoundError."""
        _, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        fake_uuid = str(uuid.uuid4())

        for c_type in ["programme", "lesson", "resource", "profile"]:
            res = client.post(
                "/api/v1/administration/moderation/cases",
                headers=mod_headers,
                json={
                    "content_type": c_type,
                    "content_id": fake_uuid,
                    "reason": "Alleged violation reported on non-existent content entity.",
                },
            )
            assert res.status_code == 404
            assert res.json()["error_code"] == f"ERR_{c_type.upper()}_NOT_FOUND"

    def test_create_moderation_case_rejects_invalid_content_type(
        self, client: TestClient, db_session: Session
    ):
        """Rejecting unsupported content types (e.g. clinical records, session notes) with 422."""
        _, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        res = client.post(
            "/api/v1/administration/moderation/cases",
            headers=mod_headers,
            json={
                "content_type": "clinical_note",
                "content_id": str(uuid.uuid4()),
                "reason": "Invalid attempt to moderate private clinical consultations.",
            },
        )
        assert res.status_code == 422

    def test_list_moderation_cases_filtering_and_pagination(
        self, client: TestClient, db_session: Session
    ):
        """Verifies filtering moderation queues by status, content_type, content_id, and search."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, lessons = _create_test_programme(db_session, creator)
        resource = _create_test_resource(db_session)

        # Create 3 cases
        case1_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Flagged for copyright investigation in syllabus material.",
            ),
            reporter_id=moderator.id,
        )
        case2_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="lesson",
                content_id=lessons[0].id,
                reason="Audio distortion and inaudible clinical instruction in lesson 1.",
            ),
            reporter_id=moderator.id,
        )
        case3_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="resource",
                content_id=resource.id,
                reason="Downloadable worksheet contains expired external hyperlinks.",
            ),
            reporter_id=moderator.id,
        )

        # 1. Filter by content_type='programme'
        res = client.get(
            "/api/v1/administration/moderation/cases?content_type=programme",
            headers=mod_headers,
        )
        assert res.status_code == 200
        items = res.json()["items"]
        assert any(c["id"] == str(case1_dto.id) for c in items)
        assert all(c["content_type"] == "programme" for c in items)

        # 2. Filter by status='pending_review'
        res_pending = client.get(
            "/api/v1/administration/moderation/cases?status=pending_review",
            headers=mod_headers,
        )
        assert res_pending.status_code == 200
        assert res_pending.json()["pagination"]["total_items"] >= 3

        # 3. Filter by search term
        res_search = client.get(
            "/api/v1/administration/moderation/cases?search=copyright",
            headers=mod_headers,
        )
        assert res_search.status_code == 200
        search_items = res_search.json()["items"]
        assert any(c["id"] == str(case1_dto.id) for c in search_items)

        # 4. Filter by specific content_id
        res_id = client.get(
            f"/api/v1/administration/moderation/cases?content_id={resource.id}",
            headers=mod_headers,
        )
        assert res_id.status_code == 200
        id_items = res_id.json()["items"]
        assert len(id_items) == 1
        assert id_items[0]["id"] == str(case3_dto.id)

    def test_get_moderation_case_detail_resolves_metadata(
        self, client: TestClient, db_session: Session
    ):
        """Case detail endpoint resolves the polymorphic target entity preview and action history."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, modules, _ = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Detailed review required for clinical syllabus accreditation.",
            ),
            reporter_id=moderator.id,
        )

        res = client.get(
            f"/api/v1/administration/moderation/cases/{case_dto.id}",
            headers=mod_headers,
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["id"] == str(case_dto.id)
        assert data["content_metadata"]["title"] == programme.title
        assert data["content_metadata"]["slug"] == programme.slug
        assert data["content_metadata"]["modules_count"] == len(modules)
        assert data["actions"] == []

    def test_unauthorized_roles_denied_case_access(
        self, client: TestClient, db_session: Session
    ):
        """Unauthorized clients or support agents cannot view or triage moderation queues."""
        client_user, _, client_headers = _create_test_user(client, db_session, "patient", ["client"])
        support_user, _, support_headers = _create_test_user(client, db_session, "agent", ["support_agent"])

        for headers in [client_headers, support_headers]:
            res = client.get("/api/v1/administration/moderation/cases", headers=headers)
            assert res.status_code == 403
            assert res.json()["error_code"] == "FORBIDDEN"


# =============================================================================
# Feature 12: Moderation Assignment & Review
# =============================================================================

class TestF12ModerationAssignmentAndReview:
    """Verifies concurrency-safe claiming, attributable reviewer decisions, and state machine."""

    def test_claim_case_transitions_to_under_review_and_audits(
        self, client: TestClient, db_session: Session
    ):
        """Claiming a pending case locks it, mutates status to under_review, and logs administrative audit."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Verify clinical practice citations.",
            ),
            reporter_id=creator.id,
        )

        res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod_headers,
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["previous_status"] == "pending_review"
        assert data["current_status"] == "under_review"
        assert data["claimed_by_user_id"] == str(moderator.id)

        # Check DB state
        reloaded = db_session.get(ModerationCase, case_dto.id)
        assert reloaded.status == "under_review"

        # Check administrative action audit entry
        audit = (
            db_session.query(AdministrativeAction)
            .filter_by(target_type="moderation_case", target_id=str(case_dto.id))
            .first()
        )
        assert audit is not None
        assert audit.action_type == "claim_moderation_case"
        assert audit.admin_user_id == moderator.id

    def test_claim_case_conflict_on_already_claimed_or_closed_case(
        self, client: TestClient, db_session: Session
    ):
        """Attempting to claim an already claimed or closed case returns 409 Conflict."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        mod1, _, mod1_headers = _create_test_user(client, db_session, "mod1", ["content_moderator"])
        mod2, _, mod2_headers = _create_test_user(client, db_session, "mod2", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Course review claim conflict test.",
            ),
        )

        # Mod1 claims case successfully
        claim_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod1_headers,
        )
        assert claim_res.status_code == 200

        # Mod2 attempts to claim already claimed case -> 409 Conflict
        conflict_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod2_headers,
        )
        assert conflict_res.status_code == 409
        assert conflict_res.json()["error_code"] == "ERR_CASE_ALREADY_CLAIMED"

        # Close the case (approve)
        moderation_service.execute_action(
            db_session,
            case_dto.id,
            ModerationActionCreateRequest(action_type="approve", reason="Content adheres to clinical standards."),
            AuthenticatedPrincipal(id=mod1.id, email=mod1.email, roles=["content_moderator"]),
        )

        # Attempt to claim closed case -> 409 Conflict
        closed_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod2_headers,
        )
        assert closed_res.status_code == 409
        assert closed_res.json()["error_code"] == "ERR_CASE_CLOSED"

    def test_execute_action_approve_and_reinstatement(
        self, client: TestClient, db_session: Session
    ):
        """Approve action sets case status to approved and reinstates previously suspended programme."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator, publication_status="suspended")

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Suspended programme submitted for re-accreditation review.",
            ),
        )

        res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={
                "action_type": "approve",
                "reason": "Author addressed clinical feedback and updated reference citations.",
            },
        )
        assert res.status_code == 200
        action_data = res.json()["data"]
        assert action_data["action_type"] == "approve"
        assert action_data["moderator_user_id"] == str(moderator.id)

        # Verify DB updates
        reloaded_case = db_session.get(ModerationCase, case_dto.id)
        assert reloaded_case.status == "approved"
        reloaded_prog = db_session.get(Programme, programme.id)
        assert reloaded_prog.publication_status == "published"

    def test_execute_action_unpublish_suspends_programme_non_destructively(
        self, client: TestClient, db_session: Session
    ):
        """Unpublish action sets case status to removed and suspends programme without destroying hierarchy."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, modules, lessons = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Critical clinical safety complaint lodged against Module 1.",
            ),
        )

        res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={
                "action_type": "unpublish",
                "reason": "Violates patient safety standards; curriculum requires major clinical overhaul.",
                "curriculum_remediation_required": True,
            },
        )
        assert res.status_code == 200

        reloaded_case = db_session.get(ModerationCase, case_dto.id)
        assert reloaded_case.status == "removed"

        reloaded_prog = db_session.get(Programme, programme.id)
        assert reloaded_prog.publication_status == "suspended"
        assert len(reloaded_prog.modules) == len(modules)
        assert sum(len(m.lessons) for m in reloaded_prog.modules) == len(lessons)

    def test_execute_action_warn_and_escalate(
        self, client: TestClient, db_session: Session
    ):
        """Verifies warn keeps content live while approve flag, and escalate sets under_review."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        # 1. Escalate case
        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Complex statutory regulatory inquiry required.",
            ),
        )
        esc_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={
                "action_type": "escalate",
                "reason": "Escalated to senior legal and compliance officer for review.",
            },
        )
        assert esc_res.status_code == 200
        assert db_session.get(ModerationCase, case_dto.id).status == "under_review"

        # 2. Issue warning
        warn_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={
                "action_type": "warn",
                "reason": "Minor formatting non-compliance; creator notified with 7-day correction deadline.",
            },
        )
        assert warn_res.status_code == 200
        assert db_session.get(ModerationCase, case_dto.id).status == "approved"
        assert db_session.get(Programme, programme.id).publication_status == "published"

    def test_case_history_and_system_actions_audit_trail(
        self, client: TestClient, db_session: Session
    ):
        """Case history returns chronological actions and system actions query lists all actions."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Multi-step review history test.",
            ),
        )

        # Action 1: escalate
        client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={"action_type": "escalate", "reason": "Initial review completed, escalated."},
        )
        # Action 2: approve
        client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={"action_type": "approve", "reason": "Final sign-off by clinical reviewer."},
        )

        # Check history
        hist_res = client.get(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/history",
            headers=mod_headers,
        )
        assert hist_res.status_code == 200
        history = hist_res.json()["data"]
        assert len(history) == 2
        assert history[0]["action_type"] == "escalate"
        assert history[1]["action_type"] == "approve"

        # Check system actions list
        act_res = client.get(
            "/api/v1/administration/moderation/actions?action_type=approve",
            headers=mod_headers,
        )
        assert act_res.status_code == 200
        act_items = act_res.json()["items"]
        assert any(a["case_id"] == str(case_dto.id) for a in act_items)


# =============================================================================
# Feature 13: Non-Destructive Programme Suspension
# =============================================================================

class TestF13NonDestructiveProgrammeSuspension:
    """Verifies Zero Data Erasure Invariant and curriculum hierarchy preservation."""

    def test_programme_suspension_preserves_curriculum_hierarchy(
        self, client: TestClient, db_session: Session
    ):
        """Suspending a programme sets status='suspended' and strictly preserves all modules and lessons."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, modules, lessons = _create_test_programme(
            db_session, creator, num_modules=3, lessons_per_module=2
        )

        pre_modules_count = len(programme.modules)
        pre_module_orders = [m.display_order for m in programme.modules]
        pre_lesson_counts = [len(m.lessons) for m in programme.modules]
        pre_lesson_orders = [[l.display_order for l in m.lessons] for m in programme.modules]
        pre_lesson_bodies = [[l.body_content for l in m.lessons] for m in programme.modules]

        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/suspend",
            headers=mod_headers,
            json={
                "reason": "Contains unsubstantiated neuro-enhancement claims requiring clinical revision.",
                "reason_category": "unsubstantiated_clinical_claims",
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["previous_status"] == "published"
        assert data["current_status"] == "suspended"
        assert data["hierarchy_preserved"] is True
        assert data["modules_count"] == pre_modules_count
        assert data["lessons_count"] == sum(pre_lesson_counts)

        # Reload from DB and verify exact preservation
        reloaded = db_session.get(Programme, programme.id)
        assert reloaded.publication_status == "suspended"
        assert len(reloaded.modules) == pre_modules_count
        assert [m.display_order for m in reloaded.modules] == pre_module_orders

        for idx, mod in enumerate(reloaded.modules):
            assert len(mod.lessons) == pre_lesson_counts[idx]
            assert [l.display_order for l in mod.lessons] == pre_lesson_orders[idx]
            assert [l.body_content for l in mod.lessons] == pre_lesson_bodies[idx]

        # Check PublicationHistory record
        pub_log = (
            db_session.query(PublicationHistory)
            .filter_by(programme_id=programme.id)
            .order_by(PublicationHistory.changed_at.desc())
            .first()
        )
        assert pub_log is not None
        assert pub_log.old_status == "published"
        assert pub_log.new_status == "suspended"
        assert pub_log.changed_by_user_id == moderator.id

    def test_cannot_suspend_already_suspended_programme(
        self, client: TestClient, db_session: Session
    ):
        """Calling suspend on an already suspended programme returns 409 Conflict."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator, publication_status="suspended")

        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/suspend",
            headers=mod_headers,
            json={"reason": "Attempting redundant suspension."},
        )
        assert res.status_code == 409
        assert res.json()["error_code"] == "ERR_PROGRAMME_ALREADY_SUSPENDED"

    def test_reinstatement_of_suspended_programme(
        self, client: TestClient, db_session: Session
    ):
        """Reinstates suspended programme to published status; rejects reinstatement of non-suspended programme."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator, publication_status="suspended")

        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/reinstate",
            headers=mod_headers,
            json={"reason": "Author completed required syllabus remediation."},
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["previous_status"] == "suspended"
        assert data["current_status"] == "published"
        assert db_session.get(Programme, programme.id).publication_status == "published"

        # Re-attempting reinstatement on already published programme -> 400
        err_res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/reinstate",
            headers=mod_headers,
            json={"reason": "Redundant reinstatement attempt."},
        )
        assert err_res.status_code == 400
        assert err_res.json()["error_code"] == "ERR_INVALID_STATUS_TRANSITION"

    def test_canonical_programme_takedown_alias(
        self, client: TestClient, db_session: Session
    ):
        """Verifies canonical takedown alias endpoint (Doc 12 §3.2) preserving curriculum."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        programme, modules, lessons = _create_test_programme(db_session, creator)

        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/takedown",
            headers=mod_headers,
            json={
                "action": "unpublish",
                "reason_category": "regulatory_non_compliance",
                "moderator_notes": "Statutory board inquiry regarding clinical scope.",
                "allow_existing_learners_access": True,
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["current_status"] == "suspended"
        assert data["hierarchy_preserved"] is True
        assert data["modules_count"] == len(modules)
        assert data["lessons_count"] == len(lessons)
        assert db_session.get(Programme, programme.id).publication_status == "suspended"

    def test_unauthorized_role_cannot_suspend_programme(
        self, client: TestClient, db_session: Session
    ):
        """Unauthorized client or support agent receives 403 Forbidden."""
        _, _, client_headers = _create_test_user(client, db_session, "patient", ["client"])
        res = client.post(
            f"/api/v1/administration/moderation/programmes/{uuid.uuid4()}/suspend",
            headers=client_headers,
            json={"reason": "Unauthorized attempt."},
        )
        assert res.status_code == 403


# =============================================================================
# Feature 14: Decoupled Professional Practice Suspension
# =============================================================================

class TestF14DecoupledProfessionalPracticeSuspension:
    """Verifies practice suspension freezes directory while strictly preserving user identity account."""

    def test_practice_suspension_delists_directory_while_user_account_remains_active(
        self, client: TestClient, db_session: Session
    ):
        """Suspending professional practice sets is_published=False, authorization='suspended', while user.account_status='active'."""
        pro_user, _, _ = _create_test_user(client, db_session, "clinician", ["professional", "client"])
        officer, _, officer_headers = _create_test_user(client, db_session, "compliance", ["compliance_officer"])
        profile, auth = _create_test_professional(db_session, pro_user, is_published=True, authorization_status="authorized")

        assert pro_user.account_status == "active"
        assert profile.is_published is True
        assert auth.authorization_status == "authorized"

        res = client.post(
            f"/api/v1/administration/professionals/{profile.id}/suspend",
            headers=officer_headers,
            json={
                "reason": "Annual license renewal pending with KMPDC. Temporary directory suspension.",
                "disciplinary_reference": "KMPDC-INQ-2026-042",
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["profile_id"] == str(profile.id)
        assert data["is_published"] is False
        assert data["authorization_status"] == "suspended"
        assert data["user_account_status"] == "active"
        assert data["user_access_preserved"]["learner_courses_active"] is True
        assert data["user_access_preserved"]["personal_therapy_active"] is True

        # Reload direct from database to confirm strict decoupling invariant
        reloaded_user = db_session.get(User, pro_user.id)
        assert reloaded_user.account_status == "active", "Human user account MUST remain strictly active!"
        reloaded_prof = db_session.get(ProfessionalProfile, profile.id)
        assert reloaded_prof.is_published is False
        reloaded_auth = db_session.get(ProfessionalAuthorization, auth.id)
        assert reloaded_auth.authorization_status == "suspended"

        # Check administrative action audit
        audit = (
            db_session.query(AdministrativeAction)
            .filter_by(target_type="professional_profile", target_id=str(profile.id))
            .first()
        )
        assert audit is not None
        assert audit.action_type == "professional_practice_suspended"
        assert audit.admin_user_id == officer.id

    def test_practice_reinstatement_restores_visibility_and_authorization(
        self, client: TestClient, db_session: Session
    ):
        """Reinstating practice restores is_published=True and authorization_status='authorized'."""
        pro_user, _, _ = _create_test_user(client, db_session, "clinician", ["professional"])
        officer, _, officer_headers = _create_test_user(client, db_session, "compliance", ["compliance_officer"])
        profile, auth = _create_test_professional(db_session, pro_user, is_published=False, authorization_status="suspended")

        res = client.post(
            f"/api/v1/administration/professionals/{profile.id}/reinstate",
            headers=officer_headers,
            json={
                "reason": "Annual practicing certificate verified with KMPDC registrar.",
                "clearance_reference": "KMPDC-CERT-2026-991",
            },
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["is_published"] is True
        assert data["authorization_status"] == "authorized"
        assert data["user_account_status"] == "active"

        reloaded_prof = db_session.get(ProfessionalProfile, profile.id)
        assert reloaded_prof.is_published is True
        reloaded_auth = db_session.get(ProfessionalAuthorization, auth.id)
        assert reloaded_auth.authorization_status == "authorized"

    def test_unauthorized_roles_cannot_suspend_professional_practice(
        self, client: TestClient, db_session: Session
    ):
        """Content moderators or general clients cannot suspend clinical practice."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod", ["content_moderator"])
        _, _, client_headers = _create_test_user(client, db_session, "patient", ["client"])

        for headers in [mod_headers, client_headers]:
            res = client.post(
                f"/api/v1/administration/professionals/{uuid.uuid4()}/suspend",
                headers=headers,
                json={"reason": "Unauthorized attempt."},
            )
            assert res.status_code == 403


# =============================================================================
# Feature 15: Non-Clinical & Non-Financial Guardrails
# =============================================================================

class TestF15NonClinicalAndNonFinancialGuardrails:
    """Verifies APP-01 (Clinical Governance) and APP-02 (Commercial Policy) Gate Compliance."""

    def test_moderation_cases_reject_clinical_types_at_schema_level(
        self, client: TestClient, db_session: Session
    ):
        """Clinical records, notes, and diagnoses cannot be targeted for content moderation."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod", ["content_moderator"])
        prohibited_types = ["clinical_note", "diagnosis", "telehealth_session", "medical_record"]

        for p_type in prohibited_types:
            res = client.post(
                "/api/v1/administration/moderation/cases",
                headers=mod_headers,
                json={
                    "content_type": p_type,
                    "content_id": str(uuid.uuid4()),
                    "reason": "Attempting to moderate private clinical consultations.",
                },
            )
            assert res.status_code == 422, f"Target type '{p_type}' must be rejected by schema validator!"

    def test_administrative_roles_lack_clinical_write_permissions(self):
        """Administrative and moderation roles possess zero clinical diagnosis or notes write permissions."""
        for role in ["platform_admin", "compliance_officer", "content_moderator"]:
            perms = ROLE_PERMISSIONS_MAP.get(role, frozenset())
            assert "clinical_note:write:assigned" not in perms
            assert "clinical_note:write:any" not in perms
            assert "clinical:diagnosis:modify" not in perms

    def test_app_01_gate_moderation_actions_never_create_clinical_relationships(
        self, client: TestClient, db_session: Session
    ):
        """APP-01 Gate: Moderating or approving a profile never creates ClientProfessionalRelationship rows."""
        pro_user, _, _ = _create_test_user(client, db_session, "clinician", ["professional"])
        moderator, _, mod_headers = _create_test_user(client, db_session, "moderator", ["content_moderator"])
        profile, _ = _create_test_professional(db_session, pro_user, is_published=False)

        pre_count = db_session.query(ClientProfessionalRelationship).count()

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="profile",
                content_id=profile.id,
                reason="Review profile bio accreditation claims.",
            ),
        )

        res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod_headers,
            json={
                "action_type": "approve",
                "reason": "Clinical qualifications verified in register.",
            },
        )
        assert res.status_code == 200

        post_count = db_session.query(ClientProfessionalRelationship).count()
        assert post_count == pre_count, "APP-01: Moderation actions must NEVER create therapist-client relationships!"

    def test_administrative_roles_lack_financial_ledger_permissions(self):
        """Administrative and moderation roles possess zero direct double-entry ledger mutation permissions."""
        for role in ["platform_admin", "compliance_officer", "content_moderator"]:
            perms = ROLE_PERMISSIONS_MAP.get(role, frozenset())
            assert "finance:ledger:write" not in perms
            assert "payment:payout:execute" not in perms

    def test_financial_remedy_emits_refund_signal_without_ledger_mutation(
        self, db_session: Session
    ):
        """APP-02 Gate: Financial restitution emits RefundRecommendedSignal with zero ledger mutation."""
        admin_user = User(
            id=uuid.uuid4(),
            email=f"admin_refund_{uuid.uuid4().hex[:8]}@psychhub.ke",
            password_hash="mock_hash_refund_test",
            account_status="active",
        )
        db_session.add(admin_user)
        db_session.flush()
        admin_id = admin_user.id
        client_id = uuid.uuid4()
        complaint_id = uuid.uuid4()
        amount = Decimal("4500.00")

        pre_tx_count = db_session.query(LedgerTransaction).count()
        pre_entry_count = db_session.query(LedgerEntry).count()

        signal = moderation_service.emit_refund_recommendation(
            db=db_session,
            admin_user_id=admin_id,
            client_user_id=client_id,
            amount=amount,
            currency="KES",
            reason="Curriculum misrepresentation verified; full course refund recommended.",
            complaint_id=complaint_id,
        )

        assert signal.source_domain == "administration"
        assert signal.client_user_id == client_id
        assert signal.amount == amount
        assert signal.currency == "KES"
        assert signal.complaint_id == complaint_id

        # Verify APP-02 Gate: Zero rows created in ledger tables
        post_tx_count = db_session.query(LedgerTransaction).count()
        post_entry_count = db_session.query(LedgerEntry).count()
        assert post_tx_count == pre_tx_count, "APP-02: Zero double-entry transactions in administration domain!"
        assert post_entry_count == pre_entry_count, "APP-02: Zero ledger entries in administration domain!"

        # Verify audit log recorded
        audit = (
            db_session.query(AdministrativeAction)
            .filter_by(action_type="refund_recommended_signal_emitted", target_id=str(client_id))
            .first()
        )
        assert audit is not None
        assert audit.admin_user_id == admin_id

    def test_emit_refund_recommendation_rejects_negative_or_zero_amount(
        self, db_session: Session
    ):
        """Refund recommendation rejects negative or zero amounts with ValidationError."""
        for invalid_amount in [Decimal("0"), Decimal("-100.00")]:
            with pytest.raises(ValidationError):
                moderation_service.emit_refund_recommendation(
                    db=db_session,
                    admin_user_id=uuid.uuid4(),
                    client_user_id=uuid.uuid4(),
                    amount=invalid_amount,
                    currency="KES",
                    reason="Invalid refund amount attempt.",
                )
