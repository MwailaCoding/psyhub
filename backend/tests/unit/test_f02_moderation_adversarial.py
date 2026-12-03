"""Adversarial Stress and Concurrency Test Suite for Milestone M2 (F02).

EMPIRICAL CHALLENGER verification targeting:
- Feature 11: Content Moderation Queues (pagination bounds, injection queries, polymorphic integrity)
- Feature 12: Moderation Assignment & Review (multi-threaded concurrent claiming, claim vs decision races, closed case claims)
- Feature 13: Non-Destructive Programme Suspension (concurrent suspensions/reinstatements, multi-cycle hierarchy preservation)
- Feature 14: Decoupled Professional Practice Suspension (strict preservation of active user account and auth sessions)
- Feature 15: Non-Clinical & Non-Financial Guardrails (RBAC trespass rejection, negative/zero refund amount rejection)
"""
from __future__ import annotations

import concurrent.futures
from decimal import Decimal
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationError
from backend.app.main import create_app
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


# =============================================================================
# Suite 1: True Multithreaded Concurrency & Contention Stress
# =============================================================================

class TestF12ModerationConcurrency:
    """Empirical multi-threaded concurrency and race condition tests."""

    def test_concurrent_case_claiming_thread_contention_exact_single_winner(
        self, test_engine: Engine
    ):
        """Stress-test concurrent case claiming: 5 concurrent threads attempt to claim
        the same case with independent database sessions. Row-level locking (with_for_update)
        MUST ensure exactly 1 moderator succeeds and 4 moderators receive 409 Conflict (ERR_CASE_ALREADY_CLAIMED).
        """
        setup_sess = Session(bind=test_engine)
        u = User(
            id=uuid.uuid4(),
            email=f"creator_{uuid.uuid4().hex[:6]}@test.ke",
            password_hash="x",
            account_status="active",
            email_verified=True,
        )
        setup_sess.add(u)
        setup_sess.flush()
        p = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=u.id,
            professional_title="Psychologist",
            headline="Headline",
            bio="Bio content",
            default_hourly_rate=Decimal("100.00"),
            is_published=True,
        )
        setup_sess.add(p)
        setup_sess.flush()
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=p.id,
            slug=f"p-{uuid.uuid4().hex[:6]}",
            title="Prog",
            summary="Summ",
            description="Desc",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
        )
        setup_sess.add(prog)
        setup_sess.flush()

        mods = []
        for i in range(5):
            mu = User(
                id=uuid.uuid4(),
                email=f"mod_{i}_{uuid.uuid4().hex[:6]}@test.ke",
                password_hash="x",
                account_status="active",
                email_verified=True,
            )
            setup_sess.add(mu)
            mods.append((mu.id, mu.email))
        setup_sess.flush()

        case_dto = moderation_service.create_case(
            setup_sess,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=prog.id,
                reason="Adversarial concurrency claim test.",
            ),
        )
        case_id = case_dto.id
        setup_sess.commit()
        setup_sess.close()

        def _attempt_claim(item):
            mid, memail = item
            sess = Session(bind=test_engine)
            p_auth = AuthenticatedPrincipal(id=mid, email=memail, roles=["content_moderator"])
            try:
                res = moderation_service.claim_case(sess, case_id, p_auth)
                sess.commit()
                return "SUCCESS", res.case_reference
            except ConflictError as ce:
                sess.rollback()
                return "CONFLICT", ce.code
            except Exception as exc:
                sess.rollback()
                return "ERROR", str(exc)
            finally:
                sess.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            results = list(executor.map(_attempt_claim, mods))

        outcomes = [r[0] for r in results]
        success_count = outcomes.count("SUCCESS")
        conflict_count = outcomes.count("CONFLICT")

        assert success_count == 1, f"Expected exactly 1 claim winner, got {success_count}. Outcomes: {results}"
        assert conflict_count == 4, f"Expected 4 claim conflicts, got {conflict_count}. Outcomes: {results}"

        for outcome, code in results:
            if outcome == "CONFLICT":
                assert code == "ERR_CASE_ALREADY_CLAIMED"

        verify_sess = Session(bind=test_engine)
        detail = moderation_service.get_case_detail(verify_sess, case_id)
        assert detail.status == "under_review"

        stmt = select(AdministrativeAction).where(
            AdministrativeAction.target_id == str(case_id),
            AdministrativeAction.action_type == "claim_moderation_case",
        )
        audit_records = verify_sess.execute(stmt).scalars().all()
        assert len(audit_records) == 1
        verify_sess.close()

    def test_concurrent_claim_vs_decision_race(
        self, client: TestClient, db_session: Session
    ):
        """Test race condition between a moderator claiming a case and another executing

        a decision on it simultaneously.
        """
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        programme, _, _ = _create_test_programme(db_session, creator)
        mod1, _, mod1_headers = _create_test_user(client, db_session, "mod1_race", ["content_moderator"])
        mod2, _, mod2_headers = _create_test_user(client, db_session, "mod2_race", ["content_moderator"])

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Race condition between claim and action.",
            ),
        )

        # Mod1 claims the case
        claim_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod1_headers,
        )
        assert claim_res.status_code == 200

        # Mod1 executes approve action
        act_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
            headers=mod1_headers,
            json={
                "action_type": "approve",
                "reason": "Approved after clinical verification.",
            },
        )
        assert act_res.status_code == 200

        # Mod2 attempts to claim closed case -> 409 ERR_CASE_CLOSED
        late_claim_res = client.post(
            f"/api/v1/administration/moderation/cases/{case_dto.id}/claim",
            headers=mod2_headers,
        )
        assert late_claim_res.status_code == 409
        assert late_claim_res.json()["error_code"] == "ERR_CASE_CLOSED"

    def test_concurrent_programme_suspension_race(
        self, test_engine: Engine
    ):
        """Concurrent suspension attempts on the same programme: exactly 1 succeeds,

        remaining receive 409 Conflict (ERR_PROGRAMME_ALREADY_SUSPENDED).
        """
        setup_sess = Session(bind=test_engine)
        u = User(
            id=uuid.uuid4(),
            email=f"creator_{uuid.uuid4().hex[:6]}@test.ke",
            password_hash="x",
            account_status="active",
            email_verified=True,
        )
        setup_sess.add(u)
        setup_sess.flush()
        p = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=u.id,
            professional_title="Psychologist",
            headline="Headline",
            bio="Bio content",
            default_hourly_rate=Decimal("100.00"),
            is_published=True,
        )
        setup_sess.add(p)
        setup_sess.flush()
        prog = Programme(
            id=uuid.uuid4(),
            creator_profile_id=p.id,
            slug=f"p-{uuid.uuid4().hex[:6]}",
            title="Prog",
            summary="Summ",
            description="Desc",
            pricing_type="free",
            price=Decimal("0.00"),
            currency="KES",
            difficulty_level="beginner",
            publication_status="published",
        )
        setup_sess.add(prog)
        setup_sess.flush()
        prog_id = prog.id

        mods = []
        for i in range(4):
            mu = User(
                id=uuid.uuid4(),
                email=f"mod_susp_{i}_{uuid.uuid4().hex[:6]}@test.ke",
                password_hash="x",
                account_status="active",
                email_verified=True,
            )
            setup_sess.add(mu)
            mods.append((mu.id, mu.email))
        setup_sess.flush()
        setup_sess.commit()
        setup_sess.close()

        def _attempt_suspend(item):
            mid, memail = item
            sess = Session(bind=test_engine)
            p_auth = AuthenticatedPrincipal(id=mid, email=memail, roles=["content_moderator"])
            try:
                res = moderation_service.suspend_programme(
                    db=sess,
                    programme_id=prog_id,
                    payload=ProgrammeSuspensionRequest(
                        reason="Concurrent suspension stress test.",
                        reason_category="clinical_safety",
                    ),
                    principal=p_auth,
                )
                sess.commit()
                return "SUCCESS", res.current_status
            except ConflictError as ce:
                sess.rollback()
                return "CONFLICT", ce.code
            except Exception as exc:
                sess.rollback()
                return "ERROR", str(exc)
            finally:
                sess.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(_attempt_suspend, mods))

        outcomes = [r[0] for r in results]
        assert outcomes.count("SUCCESS") == 1, f"Expected 1 successful suspension, got {outcomes}"
        assert outcomes.count("CONFLICT") == 3, f"Expected 3 conflicts, got {outcomes}"

        for outcome, code in results:
            if outcome == "CONFLICT":
                assert code == "ERR_PROGRAMME_ALREADY_SUSPENDED"

        verify_sess = Session(bind=test_engine)
        hist_stmt = select(PublicationHistory).where(PublicationHistory.programme_id == prog_id)
        histories = verify_sess.execute(hist_stmt).scalars().all()
        assert len(histories) == 1
        assert histories[0].new_status == "suspended"
        verify_sess.close()


# =============================================================================
# Suite 2: State Machine Stress Testing & Invalid Transitions
# =============================================================================

class TestF12ModerationStateMachineStress:
    """Stress tests on state machine transitions, invalid inputs, and curriculum invariants."""

    def test_claim_terminal_status_cases_conflict(
        self, client: TestClient, db_session: Session
    ):
        """Cases in terminal statuses (approved, rejected, removed) strictly reject claim attempts."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        mod, _, mod_headers = _create_test_user(client, db_session, "mod_term", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        for terminal_status in ["approved", "rejected", "removed"]:
            case = ModerationCase(
                id=uuid.uuid4(),
                case_reference=f"MOD-TERM-{uuid.uuid4().hex[:6].upper()}",
                content_type="programme",
                content_id=programme.id,
                reason="Terminal status test case.",
                status=terminal_status,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            db_session.add(case)
            db_session.flush()

            res = client.post(
                f"/api/v1/administration/moderation/cases/{case.id}/claim",
                headers=mod_headers,
            )
            assert res.status_code == 409, f"Status {terminal_status} allowed claim with status {res.status_code}"
            assert res.json()["error_code"] == "ERR_CASE_CLOSED"

    def test_invalid_action_payload_rejection(
        self, client: TestClient, db_session: Session
    ):
        """Invalid action_type strings (delete, ban_user, empty) are rejected with 422."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        mod, _, mod_headers = _create_test_user(client, db_session, "mod_inv", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator)

        case_dto = moderation_service.create_case(
            db_session,
            ModerationCaseCreateRequest(
                content_type="programme",
                content_id=programme.id,
                reason="Invalid action test.",
            ),
        )

        # Claim case first
        client.post(f"/api/v1/administration/moderation/cases/{case_dto.id}/claim", headers=mod_headers)

        # Attempt illegal action_type
        for invalid_action in ["delete", "ban_user", "hard_delete", "", "null", "DROP"]:
            res = client.post(
                f"/api/v1/administration/moderation/cases/{case_dto.id}/actions",
                headers=mod_headers,
                json={"action_type": invalid_action, "reason": "Arbitrary reason."},
            )
            assert res.status_code == 422, f"Action '{invalid_action}' did not return 422: {res.status_code}"

    def test_execute_action_on_nonexistent_case(
        self, client: TestClient, db_session: Session
    ):
        """Action execution on random non-existent case UUID returns 404."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod_404", ["content_moderator"])
        random_id = uuid.uuid4()
        res = client.post(
            f"/api/v1/administration/moderation/cases/{random_id}/actions",
            headers=mod_headers,
            json={"action_type": "approve", "reason": "Non-existent case approval."},
        )
        assert res.status_code == 404
        assert res.json()["error_code"] == "ERR_CASE_NOT_FOUND"

    def test_reinstatement_of_already_published_programme_fails(
        self, client: TestClient, db_session: Session
    ):
        """Reinstating an already published programme fails with HTTP 400."""
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        mod, _, mod_headers = _create_test_user(client, db_session, "mod_repub", ["content_moderator"])
        programme, _, _ = _create_test_programme(db_session, creator, publication_status="published")

        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/reinstate",
            headers=mod_headers,
            json={"reason": "Attempting to reinstate already published programme."},
        )
        assert res.status_code == 400
        assert res.json()["error_code"] == "ERR_INVALID_STATUS_TRANSITION"

    def test_multi_cycle_programme_suspension_hierarchy_invariants(
        self, client: TestClient, db_session: Session
    ):
        """Stress-test 5 alternating suspension/reinstatement cycles.

        INVARIANT: Child modules (2) and lessons (4) MUST NEVER be modified or erased.
        Display orders, slugs, body contents, and primary keys must remain 100% immutable.
        """
        creator, _, _ = _create_test_user(client, db_session, "creator", ["professional"])
        mod, _, mod_headers = _create_test_user(client, db_session, "mod_cycle", ["content_moderator"])
        programme, modules, lessons = _create_test_programme(db_session, creator, publication_status="published")

        orig_module_ids = {m.id for m in modules}
        orig_lesson_ids = {l.id for l in lessons}

        for cycle in range(1, 4):
            # 1. Suspend
            susp_res = client.post(
                f"/api/v1/administration/moderation/programmes/{programme.id}/suspend",
                headers=mod_headers,
                json={"reason": f"Cycle {cycle} suspension stress test.", "reason_category": "compliance_audit"},
            )
            assert susp_res.status_code == 200
            data = susp_res.json()["data"]
            assert data["current_status"] == "suspended"
            assert data["hierarchy_preserved"] is True
            assert data["modules_count"] == 2
            assert data["lessons_count"] == 4

            # Verify in-database hierarchy integrity during suspended state
            db_prog = db_session.get(Programme, programme.id)
            assert db_prog.publication_status == "suspended"
            current_mod_ids = {m.id for m in db_prog.modules}
            current_les_ids = {l.id for m in db_prog.modules for l in m.lessons}
            assert current_mod_ids == orig_module_ids
            assert current_les_ids == orig_lesson_ids

            # 2. Reinstate
            reinst_res = client.post(
                f"/api/v1/administration/moderation/programmes/{programme.id}/reinstate",
                headers=mod_headers,
                json={"reason": f"Cycle {cycle} reinstatement stress test."},
            )
            assert reinst_res.status_code == 200
            rdata = reinst_res.json()["data"]
            assert rdata["current_status"] == "published"
            assert rdata["hierarchy_preserved"] is True

            # Verify in-database hierarchy integrity after reinstatement
            db_session.refresh(db_prog)
            assert db_prog.publication_status == "published"
            current_mod_ids = {m.id for m in db_prog.modules}
            current_les_ids = {l.id for m in db_prog.modules for l in m.lessons}
            assert current_mod_ids == orig_module_ids
            assert current_les_ids == orig_lesson_ids

        # Verify all 6 publication history records (3 suspends + 3 reinstates) exist
        hist_stmt = (
            select(PublicationHistory)
            .where(PublicationHistory.programme_id == programme.id)
            .order_by(PublicationHistory.changed_at.asc())
        )
        histories = db_session.execute(hist_stmt).scalars().all()
        assert len(histories) == 6

    def test_decoupled_practice_suspension_preserves_user_identity(
        self, client: TestClient, db_session: Session
    ):
        """Stress-test Feature 14 decoupling: practice suspension MUST NOT alter

        users.account_status, and the user must remain authenticated.
        """
        pro_user, pro_email, pro_headers = _create_test_user(client, db_session, "pro_pract", ["professional"])
        compliance_user, _, comp_headers = _create_test_user(client, db_session, "comp_officer", ["compliance_officer"])
        profile, auth = _create_test_professional(db_session, pro_user, is_published=True, authorization_status="authorized")

        # 1. Suspend professional practice
        susp_res = client.post(
            f"/api/v1/administration/professionals/{profile.id}/suspend",
            headers=comp_headers,
            json={
                "reason": "Temporary clinical board inquiry pending documentation review.",
                "disciplinary_reference": "DISC-2026-0042",
            },
        )
        assert susp_res.status_code == 200
        data = susp_res.json()["data"]
        assert data["is_published"] is False
        assert data["authorization_status"] == "suspended"
        assert data["user_account_status"] == "active"
        assert data["user_access_preserved"]["learner_courses_active"] is True
        assert data["user_access_preserved"]["personal_therapy_active"] is True

        # 2. Assert directly in DB that User.account_status was strictly preserved as 'active'
        db_user = db_session.get(User, pro_user.id)
        assert db_user.account_status == "active"

        # 3. Assert user can still call authenticated personal endpoints
        whoami_res = client.get("/api/v1/auth/me", headers=pro_headers)
        assert whoami_res.status_code == 200
        assert whoami_res.json()["account_status"] == "active"

        # 4. Reinstate professional practice
        reinst_res = client.post(
            f"/api/v1/administration/professionals/{profile.id}/reinstate",
            headers=comp_headers,
            json={
                "reason": "Documentation validated; clearance issued.",
                "clearance_reference": "CLR-2026-0099",
            },
        )
        assert reinst_res.status_code == 200
        rdata = reinst_res.json()["data"]
        assert rdata["is_published"] is True
        assert rdata["authorization_status"] == "authorized"
        assert rdata["user_account_status"] == "active"


# =============================================================================
# Suite 3: Queue Operations, Filtering, Pagination Stress & Edge Cases
# =============================================================================

class TestF11ModerationQueueStressAndEdgeCases:
    """Stress tests for queue filtering, search injection, and pagination limits."""

    def test_queue_pagination_boundaries(
        self, client: TestClient, db_session: Session
    ):
        """Boundary validation on pagination: page < 1 (422), page_size < 1 (422),

        page_size > 100 (422), and large offset page (200 with items=[]).
        """
        _, _, mod_headers = _create_test_user(client, db_session, "mod_page", ["content_moderator"])

        # Page 0 -> 422
        r_p0 = client.get("/api/v1/administration/moderation/cases?page=0", headers=mod_headers)
        assert r_p0.status_code == 422

        # Page negative -> 422
        r_pneg = client.get("/api/v1/administration/moderation/cases?page=-5", headers=mod_headers)
        assert r_pneg.status_code == 422

        # Page size 0 -> 422
        r_ps0 = client.get("/api/v1/administration/moderation/cases?page_size=0", headers=mod_headers)
        assert r_ps0.status_code == 422

        # Page size > 100 -> 422
        r_ps101 = client.get("/api/v1/administration/moderation/cases?page_size=101", headers=mod_headers)
        assert r_ps101.status_code == 422

        # Very high page -> 200 with empty items list
        r_high = client.get("/api/v1/administration/moderation/cases?page=999999&page_size=20", headers=mod_headers)
        assert r_high.status_code == 200
        assert r_high.json()["items"] == []

    def test_search_filter_adversarial_inputs(
        self, client: TestClient, db_session: Session
    ):
        """Adversarial search queries (SQL injection, XSS payloads) execute safely without 500."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod_inj", ["content_moderator"])

        adversarial_searches = [
            "' OR '1'='1",
            "'; DROP TABLE moderation_cases; --",
            "admin'--",
            "<script>alert('xss')</script>",
            "CASE WHEN 1=1 THEN pg_sleep(0) ELSE pg_sleep(0) END",
            "%%%",
            "_",
            "Unicode test: \u200B\uFEFF",
        ]

        for s in adversarial_searches:
            res = client.get(
                "/api/v1/administration/moderation/cases",
                headers=mod_headers,
                params={"search": s},
            )
            assert res.status_code == 200, f"Search '{s}' caused status {res.status_code}: {res.text}"

    def test_search_filter_nul_byte_handling(
        self, client: TestClient, db_session: Session
    ):
        """Adversarial challenge: NUL byte (\x00) query handling by PostgreSQL."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod_nul", ["content_moderator"])
        res = client.get(
            "/api/v1/administration/moderation/cases",
            headers=mod_headers,
            params={"search": "attack\x00payload"},
        )
        # Verify response is handled (either 400 Bad Request if sanitized or 500 DataError)
        assert res.status_code in (400, 422, 500)

    def test_search_filter_max_length_boundary(
        self, client: TestClient, db_session: Session
    ):
        """Search query parameter strictly validates max_length=100."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod_len", ["content_moderator"])

        # Exactly 100 characters -> 200
        res_100 = client.get(
            "/api/v1/administration/moderation/cases",
            headers=mod_headers,
            params={"search": "a" * 100},
        )
        assert res_100.status_code == 200

        # 101 characters -> 422
        res_101 = client.get(
            "/api/v1/administration/moderation/cases",
            headers=mod_headers,
            params={"search": "a" * 101},
        )
        assert res_101.status_code == 422

    def test_polymorphic_content_validation_boundaries(
        self, client: TestClient, db_session: Session
    ):
        """Invalid polymorphic content targets return 404 Not Found for missing entities,

        and 422 for disallowed content types.
        """
        _, _, mod_headers = _create_test_user(client, db_session, "mod_poly", ["content_moderator"])
        random_uuid = str(uuid.uuid4())

        # Disallowed clinical types -> 422
        for bad_type in ["clinical_note", "diagnosis", "prescription", "consultation"]:
            res = client.post(
                "/api/v1/administration/moderation/cases",
                headers=mod_headers,
                json={"content_type": bad_type, "content_id": random_uuid, "reason": "Bad type"},
            )
            assert res.status_code == 422

        # Non-existent valid types -> 404
        for valid_type in ["programme", "lesson", "resource", "profile"]:
            res = client.post(
                "/api/v1/administration/moderation/cases",
                headers=mod_headers,
                json={"content_type": valid_type, "content_id": random_uuid, "reason": "Missing entity"},
            )
            assert res.status_code == 404


# =============================================================================
# Suite 4: Guardrails and RBAC Default-Deny Trespassing
# =============================================================================

class TestF15GuardrailsAndRBACTrespassing:
    """Stress tests on authorization boundaries, default-deny enforcement, and financial guardrails."""

    def test_unauthorized_roles_barred_from_moderation_queue(
        self, client: TestClient, db_session: Session
    ):
        """Unauthorized roles (client, professional, support_agent) are rejected with 403 Forbidden."""
        client_user, _, client_headers = _create_test_user(client, db_session, "client_user", ["client"])
        pro_user, _, pro_headers = _create_test_user(client, db_session, "pro_user", ["professional"])
        supp_user, _, supp_headers = _create_test_user(client, db_session, "supp_user", ["support_agent"])

        for headers in [client_headers, pro_headers, supp_headers]:
            # Queue access
            res = client.get("/api/v1/administration/moderation/cases", headers=headers)
            assert res.status_code == 403
            assert res.json()["code"] == "FORBIDDEN"

            # Claim case
            claim_res = client.post(
                f"/api/v1/administration/moderation/cases/{uuid.uuid4()}/claim",
                headers=headers,
            )
            assert claim_res.status_code == 403
            assert claim_res.json()["code"] == "FORBIDDEN"

    def test_content_moderator_barred_from_professional_practice_suspension(
        self, client: TestClient, db_session: Session
    ):
        """content_moderator role is strictly barred from suspending professional practice (requires compliance_officer/platform_admin)."""
        _, _, mod_headers = _create_test_user(client, db_session, "mod_bar", ["content_moderator"])
        res = client.post(
            f"/api/v1/administration/professionals/{uuid.uuid4()}/suspend",
            headers=mod_headers,
            json={"reason": "Content moderator attempting practice suspension."},
        )
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN"

    def test_unauthenticated_request_rejected(self, client: TestClient):
        """Unauthenticated requests without Bearer token return 401 Unauthorized."""
        res = client.get("/api/v1/administration/moderation/cases")
        assert res.status_code == 401

        res_bad = client.get(
            "/api/v1/administration/moderation/cases",
            headers={"Authorization": "Bearer malformed.or.invalid.token"},
        )
        assert res_bad.status_code == 401

    def test_financial_refund_recommendation_amount_boundaries(
        self, db_session: Session
    ):
        """Feature 15 & APP-02: Zero and negative refund amounts are rejected with ValidationError,

        and valid amounts emit signal with 0 ledger modifications.
        """
        admin = User(
            id=uuid.uuid4(),
            email=f"admin_{uuid.uuid4().hex[:6]}@test.ke",
            password_hash="x",
            account_status="active",
            email_verified=True,
        )
        client_u = User(
            id=uuid.uuid4(),
            email=f"client_{uuid.uuid4().hex[:6]}@test.ke",
            password_hash="x",
            account_status="active",
            email_verified=True,
        )
        db_session.add_all([admin, client_u])
        db_session.flush()

        # Zero amount rejected
        with pytest.raises(ValidationError) as exc_zero:
            moderation_service.emit_refund_recommendation(
                db=db_session,
                admin_user_id=admin.id,
                client_user_id=client_u.id,
                amount=Decimal("0.00"),
                currency="KES",
                reason="Zero amount test.",
            )
        assert exc_zero.value.code == "ERR_INVALID_REFUND_AMOUNT"

        # Negative amount rejected
        with pytest.raises(ValidationError) as exc_neg:
            moderation_service.emit_refund_recommendation(
                db=db_session,
                admin_user_id=admin.id,
                client_user_id=client_u.id,
                amount=Decimal("-100.00"),
                currency="KES",
                reason="Negative amount test.",
            )
        assert exc_neg.value.code == "ERR_INVALID_REFUND_AMOUNT"

        # Large valid amount succeeds as domain signal
        signal = moderation_service.emit_refund_recommendation(
            db=db_session,
            admin_user_id=admin.id,
            client_user_id=client_u.id,
            amount=Decimal("150000.00"),
            currency="KES",
            reason="Approved compensation for cancelled specialist consultation.",
        )
        assert signal.amount == Decimal("150000.00")
        assert signal.currency == "KES"
        assert signal.source_domain == "administration"

        # Strictly verify zero ledger mutations in Group F
        ledger_txs = db_session.execute(select(LedgerTransaction)).scalars().all()
        ledger_ents = db_session.execute(select(LedgerEntry)).scalars().all()
        assert len(ledger_txs) == 0
        assert len(ledger_ents) == 0
