"""Unit & Integration Test Suite for Milestone 1: Engagement, Intake & Consent Module (D01).

Validates:
1. APP-01 relationship creation restriction via BlockedTriggerStrategy (assert 403 / RELATIONSHIP_CREATION_BLOCKED_APP01).
2. 5-state relationship transitions (pause, close, reopen, invalid transitions rejected).
3. Dynamic intake forms, submission, answer validation for 7 question types, and immutable post-submission locking.
4. Versioned informed consent recording, verification, and withdrawal.
5. Administrative session summaries and strictly non-EHR validation (rejects diagnostic clinical notes).
6. Participant ownership guards (unrelated users denied access with 403).
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Generator, List, Optional

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import get_current_principal
from backend.app.api.dependencies.database import get_db
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.modules.engagements.repository import (
    EngagementExtensionRepository,
    EngagementsRepository,
)
from backend.app.modules.engagements.router import (
    consents_router,
    engagements_router,
    intake_router,
    router as engagements_aggregate_router,
    sessions_router,
)
from backend.app.modules.engagements.schemas import (
    AdminSummaryCreateDTO,
    FollowUpActivityCreateDTO,
    FollowUpActivityUpdateDTO,
    IntakeAnswerDTO,
    ObjectiveCreateDTO,
    ObjectiveUpdateDTO,
    ResourceAllocationCreateDTO,
)
from backend.app.modules.engagements.service import (
    ClinicalProcessNoteProhibitedException,
    ConsentService,
    EngagementsDomainService,
    EngagementService,
    IntakeService,
    InvalidAnswerFormatException,
    InvalidStateTransitionException,
    MissingRequiredQuestionsException,
    NotRelationshipParticipantException,
    SubmissionAlreadyFinalizedException,
)
from backend.app.modules.engagements.trigger_strategy import (
    BlockedTriggerStrategy,
    RelationshipCreationBlockedException,
)
from psychhub_db.models.engagements import (
    ClientProfessionalRelationship,
    ConsentRecord,
    ConsentType,
    ConsentVersion,
    IntakeForm,
    IntakeQuestion,
    IntakeResponse,
    IntakeSubmission,
)
from psychhub_db.models.identity import User
from psychhub_db.models.professionals import ProfessionalCategory, ProfessionalProfile


# =============================================================================
# FIXTURES & HELPERS
# =============================================================================

@pytest.fixture(autouse=True)
def _reset_extension_repo():
    """Ensure in-memory extension repository is clean for each test."""
    EngagementExtensionRepository.reset()
    yield
    EngagementExtensionRepository.reset()


def make_test_user(db: Session, email_prefix: str, role: str = "client") -> User:
    """Creates a real database User record for FK integrity."""
    user = User(
        id=uuid.uuid4(),
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@psychhub.ke",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$fake_hash_for_testing",
        account_status="active",
        email_verified=True,
    )
    db.add(user)
    db.flush()
    return user


def make_test_professional_profile(db: Session, user: User) -> ProfessionalProfile:
    """Creates a ProfessionalProfile linked to the user."""
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        professional_title="Licensed Clinical Psychologist",
        headline="Specialist in CBT and Mindfulness",
        bio="Experienced practitioner serving adult and adolescent clients.",
        consultation_duration_minutes=50,
        default_hourly_rate=4500.00,
        currency="KES",
        is_published=True,
    )
    db.add(profile)
    db.flush()
    return profile


@pytest.fixture
def test_setup(db_session: Session) -> Dict[str, Any]:
    """Sets up a complete clinical participant topology."""
    client_user = make_test_user(db_session, "client_d01", role="client")
    pro_user = make_test_user(db_session, "pro_d01", role="professional")
    other_user = make_test_user(db_session, "other_d01", role="client")
    admin_user = make_test_user(db_session, "admin_d01", role="platform_admin")

    pro_profile = make_test_professional_profile(db_session, pro_user)

    client_principal = AuthenticatedPrincipal(
        id=client_user.id,
        email=client_user.email,
        roles=["client"],
        is_email_verified=True,
    )
    pro_principal = AuthenticatedPrincipal(
        id=pro_user.id,
        email=pro_user.email,
        roles=["professional"],
        is_email_verified=True,
    )
    other_principal = AuthenticatedPrincipal(
        id=other_user.id,
        email=other_user.email,
        roles=["client"],
        is_email_verified=True,
    )
    admin_principal = AuthenticatedPrincipal(
        id=admin_user.id,
        email=admin_user.email,
        roles=["platform_admin", "super_admin"],
        is_email_verified=True,
    )

    return {
        "client_user": client_user,
        "pro_user": pro_user,
        "other_user": other_user,
        "admin_user": admin_user,
        "pro_profile": pro_profile,
        "client_principal": client_principal,
        "pro_principal": pro_principal,
        "other_principal": other_principal,
        "admin_principal": admin_principal,
    }


@pytest.fixture
def api_client(client: TestClient, db_session: Session) -> Generator[TestClient, None, None]:
    """Mounts engagements domain routers on the test client app."""
    app: FastAPI = client.app  # type: ignore

    # Mount master engagements aggregate router under /api/v1
    app.include_router(engagements_aggregate_router, prefix="/api/v1")

    yield client


# =============================================================================
# 1. APP-01 GOVERNANCE RESTRICTION & TRIGGER STRATEGY TESTS
# =============================================================================

class TestApp01RelationshipRestriction:
    """Verifies that automated relationship creation triggers are strictly blocked under APP-01."""

    def test_app01_blocked_trigger_strategy_can_create_returns_false(self, test_setup: Dict[str, Any]):
        strategy = BlockedTriggerStrategy()
        client_id = test_setup["client_user"].id
        pro_id = test_setup["pro_profile"].id

        # Verify all prohibited triggers evaluate to False
        for trigger in strategy.PROHIBITED_TRIGGERS:
            assert strategy.can_create_relationship(trigger, client_id, pro_id) is False

        # Any arbitrary trigger must also evaluate to False
        assert strategy.can_create_relationship("unknown_trigger", client_id, pro_id) is False

    def test_app01_blocked_trigger_strategy_raises_forbidden_exception(self, test_setup: Dict[str, Any]):
        strategy = BlockedTriggerStrategy()
        client_id = test_setup["client_user"].id
        pro_id = test_setup["pro_profile"].id

        with pytest.raises(RelationshipCreationBlockedException) as exc_info:
            strategy.execute_trigger("user_registration", client_id, pro_id)

        exc = exc_info.value
        assert exc.status_code == 403
        assert exc.code == "RELATIONSHIP_CREATION_BLOCKED_APP01"
        assert "governance restriction APP-01" in exc.message
        assert exc.details["governance_rule"] == "APP-01"
        assert exc.details["trigger_event"] == "user_registration"

    def test_app01_api_direct_relationship_creation_returns_403(
        self, api_client: TestClient, test_setup: Dict[str, Any], db_session: Session
    ):
        """API POST /api/v1/engagements/relationships must return RFC 7807 403 Forbidden under APP-01."""
        client_principal = test_setup["client_principal"]
        pro_profile = test_setup["pro_profile"]

        app = api_client.app  # type: ignore
        app.dependency_overrides[get_current_principal] = lambda: client_principal

        try:
            res = api_client.post(
                "/api/v1/engagements/relationships",
                json={
                    "professional_profile_id": str(pro_profile.id),
                    "client_intake_notes": "Seeking support for workplace burnout.",
                    "preferred_modality": "CBT",
                },
            )
            assert res.status_code == 403, res.text
            body = res.json()
            # Assert RFC 7807 problem details
            assert body["code"] == "RELATIONSHIP_CREATION_BLOCKED_APP01"
            assert "APP-01" in body["message"]
            assert body["governance_rule"] == "APP-01"
        finally:
            app.dependency_overrides.pop(get_current_principal, None)

    def test_app01_domain_service_blocks_automated_trigger(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        """EngagementsDomainService.execute_relationship_trigger must raise 403 under APP-01."""
        domain_service = EngagementsDomainService(db_session)
        client_id = test_setup["client_user"].id
        pro_id = test_setup["pro_profile"].id

        with pytest.raises(RelationshipCreationBlockedException) as exc_info:
            domain_service.execute_relationship_trigger("on_booking_initiated", client_id, pro_id)

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "RELATIONSHIP_CREATION_BLOCKED_APP01"


# =============================================================================
# 2. 5-STATE RELATIONSHIP MACHINE & TRANSITIONS
# =============================================================================

class TestRelationshipStateMachine:
    """Verifies the 5-state relationship machine (draft/pending, active, paused, closed, reopened)."""

    def test_relationship_accept_transition_pending_to_active(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        # Create relationship in pending status
        rel = repo.create_relationship(client.id, pro_profile.id, status="pending")
        assert rel.status == "pending"

        # Professional accepts
        accepted = service.accept_relationship(rel.id, pro_principal)
        assert accepted.status == "active"
        assert accepted.established_at is not None

        # Verify DB reflection
        db_rel = repo.get_relationship_by_id(rel.id)
        assert db_rel is not None
        assert db_rel.status == "active"

    def test_relationship_pause_and_resume_transitions(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        client_principal = test_setup["client_principal"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # Client pauses care
        paused = service.pause_relationship(rel.id, client_principal, pause_reason="Vacation trip for 3 weeks")
        assert paused.status == "paused"

        # Professional resumes care
        resumed = service.resume_relationship(rel.id, pro_principal)
        assert resumed.status == "active"

    def test_relationship_close_and_reopen_transitions(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        client_principal = test_setup["client_principal"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # Close care
        closed = service.close_relationship(rel.id, pro_principal, reason="Treatment goals fully met")
        assert closed.status == "closed"
        assert closed.terminated_at is not None

        # Reopen care
        reopened = service.reopen_relationship(rel.id, client_principal, reopen_reason="Requesting follow-up maintenance sessions")
        assert reopened.status == "reopened"
        assert reopened.terminated_at is None

        # Professional accepts re-engagement
        accepted = service.accept_relationship(rel.id, pro_principal)
        assert accepted.status == "active"

    def test_relationship_invalid_state_transitions_rejected(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        # 1. Pending cannot be paused directly
        rel_pending = repo.create_relationship(client.id, pro_profile.id, status="pending")
        with pytest.raises(InvalidStateTransitionException):
            service.pause_relationship(rel_pending.id, pro_principal, pause_reason="Cannot pause unestablished care")

        # 2. Resuming an active relationship is invalid
        rel_active = repo.create_relationship(client.id, pro_profile.id, status="active")
        with pytest.raises(InvalidStateTransitionException):
            service.resume_relationship(rel_active.id, pro_principal)

        # 3. Pausing a closed relationship is invalid
        rel_closed = repo.create_relationship(client.id, pro_profile.id, status="closed")
        with pytest.raises(InvalidStateTransitionException):
            service.pause_relationship(rel_closed.id, pro_principal, pause_reason="Invalid")

        # 4. Reopening an active relationship is invalid
        with pytest.raises(InvalidStateTransitionException):
            service.reopen_relationship(rel_active.id, pro_principal, reopen_reason="Already active")

        # 5. Closing an already closed relationship is rejected
        with pytest.raises(InvalidStateTransitionException):
            service.close_relationship(rel_closed.id, pro_principal, reason="Already closed")


# =============================================================================
# 3. DYNAMIC INTAKE QUESTIONNAIRES & IMMUTABLE SUBMISSIONS
# =============================================================================

class TestDynamicIntakeEngine:
    """Verifies dynamic intake questionnaire definition, 7 question types, and immutable locking."""

    @pytest.fixture
    def intake_form(self, db_session: Session) -> IntakeForm:
        """Sets up a comprehensive intake form covering all 7 supported question types."""
        repo = EngagementsRepository(db_session)
        form = repo.create_intake_form(
            title="Comprehensive Adult Psychological Intake",
            description="Multi-factor clinical triage questionnaire",
            is_active=True,
        )

        # 1. Text
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="preferred_name",
            question_text="What preferred name would you like us to use?",
            question_type="text",
            is_required=False,
            display_order=1,
        )
        # 2. Textarea
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="presenting_concern",
            question_text="Please describe your primary reasons for seeking therapy today:",
            question_type="textarea",
            is_required=True,
            display_order=2,
        )
        # 3. Boolean
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="prior_therapy",
            question_text="Have you attended psychotherapy before?",
            question_type="boolean",
            is_required=True,
            display_order=3,
        )
        # 4. Single Choice
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="symptom_duration",
            question_text="How long have you experienced these symptoms?",
            question_type="single_choice",
            options=json.dumps([
                {"value": "lt_1m", "label": "Less than 1 month"},
                {"value": "1_6m", "label": "1 to 6 months"},
                {"value": "gt_6m", "label": "More than 6 months"},
            ]),
            is_required=True,
            display_order=4,
        )
        # 5. Multi Choice
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="symptom_domains",
            question_text="Select all domains causing significant disruption:",
            question_type="multi_choice",
            options=json.dumps([
                {"value": "sleep", "label": "Sleep"},
                {"value": "work", "label": "Work/Studies"},
                {"value": "relationships", "label": "Relationships"},
            ]),
            is_required=False,
            display_order=5,
        )
        # 6. Likert Scale
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="distress_level",
            question_text="Rate your current distress on a scale from 1 (mild) to 5 (severe):",
            question_type="likert_scale",
            options=json.dumps({"min_val": 1, "max_val": 5}),
            is_required=True,
            display_order=6,
        )
        # 7. Number
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="average_sleep_hours",
            question_text="On average, how many hours do you sleep per night?",
            question_type="number",
            is_required=False,
            display_order=7,
        )
        # 8. Date
        repo.create_intake_question(
            intake_form_id=form.id,
            question_key="symptom_onset_date",
            question_text="Approximate date when you first noticed these challenges:",
            question_type="date",
            is_required=False,
            display_order=8,
        )

        return form

    def test_dynamic_intake_form_retrieval(
        self, db_session: Session, intake_form: IntakeForm
    ):
        service = IntakeService(db_session)
        schema = service.get_form_schema(intake_form.id)
        assert schema.id == intake_form.id
        assert len(schema.questions) == 8
        assert [q.question_type for q in schema.questions] == [
            "text", "textarea", "boolean", "single_choice",
            "multi_choice", "likert_scale", "number", "date"
        ]

    def test_intake_answer_validation_rules(
        self, db_session: Session, test_setup: Dict[str, Any], intake_form: IntakeForm
    ):
        service = IntakeService(db_session)
        client_principal = test_setup["client_principal"]
        sub = service.create_submission(client_principal, intake_form.id)
        schema = service.get_form_schema(intake_form.id)
        q_map = {q.question_key: q for q in schema.questions}

        # 1. Invalid boolean
        with pytest.raises(InvalidAnswerFormatException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["prior_therapy"].id, response_value="not_a_bool")],
            )

        # 2. Invalid number
        with pytest.raises(InvalidAnswerFormatException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["average_sleep_hours"].id, response_value="not_a_number")],
            )

        # 3. Invalid date
        with pytest.raises(InvalidAnswerFormatException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["symptom_onset_date"].id, response_value="invalid-date-format")],
            )

        # 4. Invalid Likert scale (out of range 1..5)
        with pytest.raises(InvalidAnswerFormatException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["distress_level"].id, response_value="10")],
            )

        # 5. Invalid single choice option
        with pytest.raises(InvalidAnswerFormatException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["symptom_duration"].id, response_value="illegal_choice")],
            )

        # 6. Valid answers succeed
        saved = service.autosave_answers(
            sub.id,
            client_principal,
            [
                IntakeAnswerDTO(question_id=q_map["prior_therapy"].id, response_value="true"),
                IntakeAnswerDTO(question_id=q_map["average_sleep_hours"].id, response_value="6.5"),
                IntakeAnswerDTO(question_id=q_map["symptom_onset_date"].id, response_value="2026-01-15"),
                IntakeAnswerDTO(question_id=q_map["distress_level"].id, response_value="4"),
                IntakeAnswerDTO(question_id=q_map["symptom_duration"].id, response_value="1_6m"),
                IntakeAnswerDTO(question_id=q_map["presenting_concern"].id, response_value="Severe insomnia and workplace stress"),
            ],
        )
        assert saved == 6

    def test_missing_mandatory_questions_blocks_submission(
        self, db_session: Session, test_setup: Dict[str, Any], intake_form: IntakeForm
    ):
        service = IntakeService(db_session)
        client_principal = test_setup["client_principal"]
        sub = service.create_submission(client_principal, intake_form.id)
        schema = service.get_form_schema(intake_form.id)
        q_map = {q.question_key: q for q in schema.questions}

        # Save only 1 required question
        service.autosave_answers(
            sub.id,
            client_principal,
            [IntakeAnswerDTO(question_id=q_map["prior_therapy"].id, response_value="true")],
        )

        # Attempt to finalize
        with pytest.raises(MissingRequiredQuestionsException) as exc_info:
            service.finalize_submission(sub.id, client_principal)

        missing = exc_info.value.details["missing_questions"]
        assert "presenting_concern" in missing
        assert "distress_level" in missing

    def test_submission_finalization_enforces_immutable_locking(
        self, db_session: Session, test_setup: Dict[str, Any], intake_form: IntakeForm
    ):
        service = IntakeService(db_session)
        client_principal = test_setup["client_principal"]
        sub = service.create_submission(client_principal, intake_form.id)
        schema = service.get_form_schema(intake_form.id)
        q_map = {q.question_key: q for q in schema.questions}

        # Answer all mandatory questions
        service.autosave_answers(
            sub.id,
            client_principal,
            [
                IntakeAnswerDTO(question_id=q_map["presenting_concern"].id, response_value="Panic attacks"),
                IntakeAnswerDTO(question_id=q_map["prior_therapy"].id, response_value="false"),
                IntakeAnswerDTO(question_id=q_map["symptom_duration"].id, response_value="lt_1m"),
                IntakeAnswerDTO(question_id=q_map["distress_level"].id, response_value="3"),
            ],
        )

        # Finalize questionnaire
        finalized = service.finalize_submission(sub.id, client_principal)
        assert finalized.submission_status == "submitted"
        assert finalized.submitted_at is not None

        # Attempting to edit answers after finalization MUST be blocked
        with pytest.raises(SubmissionAlreadyFinalizedException):
            service.autosave_answers(
                sub.id,
                client_principal,
                [IntakeAnswerDTO(question_id=q_map["presenting_concern"].id, response_value="Edited answer")],
            )

        # Attempting to finalize again MUST be blocked
        with pytest.raises(SubmissionAlreadyFinalizedException):
            service.finalize_submission(sub.id, client_principal)


# =============================================================================
# 4. VERSIONED INFORMED CONSENT ENGINE
# =============================================================================

class TestInformedConsentEngine:
    """Verifies versioned consent capture, verification preconditions, and withdrawal."""

    @pytest.fixture
    def consent_topology(self, db_session: Session) -> Dict[str, Any]:
        repo = EngagementsRepository(db_session)
        ct_mandatory = repo.create_consent_type(
            code="clinical_engagement_consent",
            name="Clinical Engagement Informed Consent",
            description="Governs confidentiality boundaries and therapeutic scope",
            is_mandatory=True,
        )
        ct_optional = repo.create_consent_type(
            code="optional_research_consent",
            name="Anonymized Research Consent",
            description="Allows anonymized clinical trend studies",
            is_mandatory=False,
        )
        cv_mandatory_v1 = repo.create_consent_version(
            consent_type_id=ct_mandatory.id,
            version_number="v1.0",
            title="PsychHub Clinical Engagement Consent v1.0",
            content_text="Detailed terms of engagement, privacy, and limits of confidentiality...",
            is_published=True,
        )
        cv_optional_v1 = repo.create_consent_version(
            consent_type_id=ct_optional.id,
            version_number="v1.0",
            title="PsychHub Research Participation v1.0",
            content_text="Terms regarding anonymized research...",
            is_published=True,
        )
        return {
            "ct_mandatory": ct_mandatory,
            "ct_optional": ct_optional,
            "cv_mandatory": cv_mandatory_v1,
            "cv_optional": cv_optional_v1,
        }

    def test_consent_preconditions_and_grant_flow(
        self, db_session: Session, test_setup: Dict[str, Any], consent_topology: Dict[str, Any]
    ):
        service = ConsentService(db_session)
        client = test_setup["client_user"]
        client_principal = test_setup["client_principal"]
        cv_mandatory = consent_topology["cv_mandatory"]

        # 1. Before granting consent: verify_mandatory_consents should return not satisfied
        verif_pre = service.verify_mandatory_consents(client.id)
        assert verif_pre.all_satisfied is False
        assert "clinical_engagement_consent" in verif_pre.pending_consents

        # 2. Grant affirmative consent: captures IP and user agent
        record = service.record_consent_grant(
            principal=client_principal,
            consent_version_id=cv_mandatory.id,
            ip_address="197.232.88.10",
            user_agent="Mozilla/5.0 (PsychHub Mobile)",
        )
        assert record.status == "granted"
        assert record.ip_address == "197.232.88.10"
        assert record.user_agent == "Mozilla/5.0 (PsychHub Mobile)"
        assert record.granted_at is not None

        # 3. After granting: mandatory consents must be satisfied
        verif_post = service.verify_mandatory_consents(client.id)
        assert verif_post.all_satisfied is True
        assert len(verif_post.pending_consents) == 0

    def test_consent_withdrawal(
        self, db_session: Session, test_setup: Dict[str, Any], consent_topology: Dict[str, Any]
    ):
        service = ConsentService(db_session)
        client_principal = test_setup["client_principal"]
        cv_optional = consent_topology["cv_optional"]

        # Grant optional consent
        rec = service.record_consent_grant(
            principal=client_principal,
            consent_version_id=cv_optional.id,
            ip_address="127.0.0.1",
        )
        assert rec.status == "granted"

        # Withdraw consent
        withdrawn = service.withdraw_consent(
            record_id=rec.id,
            principal=client_principal,
            withdrawal_reason="No longer wish to participate in anonymized research",
        )
        assert withdrawn.status == "withdrawn"
        assert withdrawn.withdrawn_at is not None

    def test_domain_service_consent_status_check(
        self, db_session: Session, test_setup: Dict[str, Any], consent_topology: Dict[str, Any]
    ):
        domain_service = EngagementsDomainService(db_session)
        client = test_setup["client_user"]
        client_principal = test_setup["client_principal"]
        cv_mandatory = consent_topology["cv_mandatory"]

        # Before grant
        assert domain_service.get_client_consent_status(client.id, "clinical_engagement_consent") is False

        # Grant
        consent_service = ConsentService(db_session)
        consent_service.record_consent_grant(client_principal, cv_mandatory.id, "10.0.0.1")

        # After grant
        assert domain_service.get_client_consent_status(client.id, "clinical_engagement_consent") is True


# =============================================================================
# 5. ADMINISTRATIVE SESSION SUMMARIES & STRICTLY NON-EHR VALIDATION
# =============================================================================

class TestAdministrativeSummariesAndNonEHRValidation:
    """Verifies administrative attendance summaries and strict rejection of diagnostic EHR notes."""

    def test_create_administrative_summary_success(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")
        session_id = uuid.uuid4()

        dto = AdminSummaryCreateDTO(
            session_id=session_id,
            attendance_status="attended",
            administrative_notes="Reviewed sleep hygiene routines and evening stimulus control techniques.",
            action_items=[
                "Complete sleep diary for 5 consecutive nights",
                "Practice evening progressive muscle relaxation",
            ],
            recommended_next_interval_days=7,
        )

        summary = service.create_admin_summary(rel.id, pro_principal, dto)
        assert summary.relationship_id == rel.id
        assert summary.session_id == session_id
        assert summary.attendance_status == "attended"
        assert len(summary.action_items) == 2

        # Verify retrieval by session ID
        retrieved = service.get_summary_by_session_id(session_id, pro_principal)
        assert retrieved.id == summary.id

    def test_admin_summary_rejects_diagnostic_codes_and_clinical_process_notes(
        self, test_setup: Dict[str, Any]
    ):
        session_id = uuid.uuid4()

        # 1. Reject ICD-10 diagnostic code F32.9
        with pytest.raises(ValueError) as exc1:
            AdminSummaryCreateDTO(
                session_id=session_id,
                attendance_status="attended",
                administrative_notes="Client presents with symptoms consistent with code F32.9 recurrent depression.",
            )
        assert "prohibited clinical EHR terminology or diagnostic code" in str(exc1.value)

        # 2. Reject DSM-5 reference
        with pytest.raises(ValueError) as exc2:
            AdminSummaryCreateDTO(
                session_id=session_id,
                attendance_status="attended",
                administrative_notes="Assessment meets criteria for DSM-5 diagnosis.",
            )
        assert "prohibited clinical EHR terminology" in str(exc2.value)

        # 3. Reject psychotherapy process notes
        with pytest.raises(ValueError) as exc3:
            AdminSummaryCreateDTO(
                session_id=session_id,
                attendance_status="attended",
                administrative_notes="Psychotherapy process notes: explored early childhood attachment wounds.",
            )
        assert "prohibited clinical EHR terminology" in str(exc3.value)

        # 4. Reject medication prescriptions
        with pytest.raises(ValueError) as exc4:
            AdminSummaryCreateDTO(
                session_id=session_id,
                attendance_status="attended",
                administrative_notes="Discussed medication prescription and dosage adjustments.",
            )
        assert "prohibited clinical EHR terminology" in str(exc4.value)

        # 5. Reject diagnostic condition in action items
        with pytest.raises(ValueError) as exc5:
            AdminSummaryCreateDTO(
                session_id=session_id,
                attendance_status="attended",
                administrative_notes="Operational session review",
                action_items=["Complete intake screening for schizophrenia"],
            )
        assert "prohibited clinical EHR terminology" in str(exc5.value)


# =============================================================================
# 6. COLLABORATIVE OBJECTIVES & HOMEWORK ACTIVITIES
# =============================================================================

class TestCollaborativeObjectivesAndActivities:
    """Verifies collaborative care goals, milestone updates, and homework assignments."""

    def test_collaborative_objectives_lifecycle(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # 1. Author objective
        obj = service.create_objective(
            relationship_id=rel.id,
            principal=pro_principal,
            dto=ObjectiveCreateDTO(
                title="Improve sleep latency to under 30 minutes",
                description="Establish consistent stimulus control routine",
                target_date="2026-12-31",
                milestones=[
                    {"name": "No screens in bed", "completed": False},
                    {"name": "Regular wake-up time", "completed": False},
                ],
            ),
        )
        assert obj.title == "Improve sleep latency to under 30 minutes"
        assert len(obj.milestones) == 2

        # 2. Update milestone completion
        updated = service.update_objective(
            objective_id=obj.id,
            principal=pro_principal,
            dto=ObjectiveUpdateDTO(
                completed_milestones=[0],
                status="achieved",
            ),
        )
        assert updated.status == "achieved"
        assert updated.milestones[0]["completed"] is True

        # 3. List objectives
        objs = service.list_objectives(rel.id, pro_principal)
        assert len(objs) == 1

    def test_follow_up_activity_assignment_and_completion(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        client_principal = test_setup["client_principal"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # Professional assigns activity
        act = service.create_activity(
            relationship_id=rel.id,
            principal=pro_principal,
            dto=FollowUpActivityCreateDTO(
                title="Thought Challenging Log",
                instructions="Record catastrophic thoughts when stress levels rise and evaluate alternatives.",
                due_date="2026-11-20",
            ),
        )
        assert act.status == "pending"

        # Client completes activity with reflections
        completed = service.complete_activity(
            activity_id=act.id,
            principal=client_principal,
            dto=FollowUpActivityUpdateDTO(
                status="completed",
                client_reflections="Recognized that work deadlines were driving the fear response.",
            ),
        )
        assert completed.status == "completed"
        assert "fear response" in (completed.client_reflections or "")


# =============================================================================
# 7. PARTICIPANT OWNERSHIP GUARDS (DEFENSE-IN-DEPTH)
# =============================================================================

class TestParticipantOwnershipGuards:
    """Verifies that unauthorized/unrelated users are denied access with HTTP 403 Forbidden."""

    def test_unrelated_user_denied_relationship_access(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        unrelated_principal = test_setup["other_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # Unrelated user attempting to get relationship detail must receive 403
        with pytest.raises(NotRelationshipParticipantException) as exc_info:
            service.get_relationship(rel.id, unrelated_principal)

        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "NOT_RELATIONSHIP_PARTICIPANT"

    def test_unrelated_user_denied_intake_submission_access(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = IntakeService(db_session)
        client_principal = test_setup["client_principal"]
        unrelated_principal = test_setup["other_principal"]

        form = repo.create_intake_form(title="Form A", is_active=True)
        sub = service.create_submission(client_principal, form.id)

        # Unrelated user inspecting submission
        with pytest.raises(Exception) as exc_info:
            service.get_submission(sub.id, unrelated_principal)

        assert getattr(exc_info.value, "status_code", 403) == 403

    def test_supervisor_permitted_access_override(
        self, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        service = EngagementService(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        admin_principal = test_setup["admin_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")

        # Admin/supervisor has legitimate supervisory access
        detail = service.get_relationship(rel.id, admin_principal)
        assert detail.id == rel.id


# =============================================================================
# 8. HTTP API ROUTER INTEGRATION TESTS
# =============================================================================

class TestEngagementsAPIRoutes:
    """Verifies end-to-end HTTP API request/response flows with Group A response envelopes."""

    def test_api_relationships_lifecycle_endpoints(
        self, api_client: TestClient, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        app: FastAPI = api_client.app  # type: ignore
        app.dependency_overrides[get_current_principal] = lambda: pro_principal

        try:
            # 1. Accept pending relationship
            rel = repo.create_relationship(client.id, pro_profile.id, status="pending")
            accept_res = api_client.post(f"/api/v1/engagements/relationships/{rel.id}/accept")
            assert accept_res.status_code == 200, accept_res.text
            assert accept_res.json()["data"]["status"] == "active"

            # 2. Pause relationship
            pause_res = api_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/pause",
                json={"pause_reason": "Client travelling for holiday"},
            )
            assert pause_res.status_code == 200, pause_res.text
            assert pause_res.json()["data"]["status"] == "paused"

            # 3. Close relationship
            close_res = api_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/close",
                json={"closure_reason": "Client moved to another jurisdiction"},
            )
            assert close_res.status_code == 200, close_res.text
            assert close_res.json()["data"]["status"] == "closed"

            # 4. Reopen relationship
            reopen_res = api_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/reopen",
                json={"reopen_reason": "Client returned and requested re-engagement"},
            )
            assert reopen_res.status_code == 200, reopen_res.text
            assert reopen_res.json()["data"]["status"] == "reopened"
        finally:
            app.dependency_overrides.pop(get_current_principal, None)

    def test_api_intake_questionnaire_http_flow(
        self, api_client: TestClient, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        client_principal = test_setup["client_principal"]
        app: FastAPI = api_client.app  # type: ignore

        # Create intake form
        form = repo.create_intake_form(title="API Intake Form", is_active=True)
        q1 = repo.create_intake_question(
            intake_form_id=form.id,
            question_key="sleep_issue",
            question_text="Describe your sleep challenge:",
            question_type="textarea",
            is_required=True,
            display_order=1,
        )

        app.dependency_overrides[get_current_principal] = lambda: client_principal

        try:
            # 1. List forms
            list_res = api_client.get("/api/v1/intake/forms")
            assert list_res.status_code == 200
            assert len(list_res.json()["data"]) >= 1

            # 2. Get form schema
            schema_res = api_client.get(f"/api/v1/intake/forms/{form.id}")
            assert schema_res.status_code == 200
            assert schema_res.json()["data"]["title"] == "API Intake Form"

            # 3. Create draft submission
            sub_res = api_client.post(
                "/api/v1/intake/submissions",
                json={"intake_form_id": str(form.id)},
            )
            assert sub_res.status_code == 201
            sub_id = sub_res.json()["data"]["id"]

            # 4. Autosave answer
            save_res = api_client.patch(
                f"/api/v1/intake/submissions/{sub_id}/answers",
                json={
                    "answers": [
                        {"question_id": str(q1.id), "response_value": "Waking up frequently at 3am"}
                    ]
                },
            )
            assert save_res.status_code == 200
            assert save_res.json()["data"]["saved_count"] == 1

            # 5. Finalize submission
            final_res = api_client.post(f"/api/v1/intake/submissions/{sub_id}/submit")
            assert final_res.status_code == 200
            assert final_res.json()["data"]["submission_status"] == "submitted"

            # 6. Post-finalization edits must fail with 403
            blocked_edit = api_client.patch(
                f"/api/v1/intake/submissions/{sub_id}/answers",
                json={
                    "answers": [
                        {"question_id": str(q1.id), "response_value": "Attempt to edit locked questionnaire"}
                    ]
                },
            )
            assert blocked_edit.status_code == 403
        finally:
            app.dependency_overrides.pop(get_current_principal, None)

    def test_api_consent_http_flow(
        self, api_client: TestClient, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        client_principal = test_setup["client_principal"]
        app: FastAPI = api_client.app  # type: ignore

        ct = repo.create_consent_type(
            code="api_test_consent",
            name="API Test Consent",
            description="Testing consent endpoints",
            is_mandatory=True,
        )
        cv = repo.create_consent_version(
            consent_type_id=ct.id,
            version_number="v1.0",
            title="API Consent v1.0",
            content_text="Legal agreement text...",
            is_published=True,
        )

        app.dependency_overrides[get_current_principal] = lambda: client_principal

        try:
            # 1. List consent types
            list_res = api_client.get("/api/v1/consents/types")
            assert list_res.status_code == 200
            assert any(t["consent_type_code"] == "api_test_consent" for t in list_res.json()["data"])

            # 2. Record affirmative consent grant
            grant_res = api_client.post(
                "/api/v1/consents/records",
                json={"consent_version_id": str(cv.id)},
            )
            assert grant_res.status_code == 201
            record_id = grant_res.json()["data"]["id"]
            assert grant_res.json()["data"]["status"] == "granted"

            # 3. Withdraw consent
            withdraw_res = api_client.post(
                f"/api/v1/consents/records/{record_id}/withdraw",
                json={"withdrawal_reason": "Revoking consent via API"},
            )
            assert withdraw_res.status_code == 200
            assert withdraw_res.json()["data"]["status"] == "withdrawn"
        finally:
            app.dependency_overrides.pop(get_current_principal, None)

    def test_api_non_ehr_administrative_summary_validation(
        self, api_client: TestClient, db_session: Session, test_setup: Dict[str, Any]
    ):
        repo = EngagementsRepository(db_session)
        client = test_setup["client_user"]
        pro_profile = test_setup["pro_profile"]
        pro_principal = test_setup["pro_principal"]

        rel = repo.create_relationship(client.id, pro_profile.id, status="active")
        app: FastAPI = api_client.app  # type: ignore
        app.dependency_overrides[get_current_principal] = lambda: pro_principal

        try:
            # 1. Valid non-EHR summary succeeds with 201
            session_id = uuid.uuid4()
            valid_res = api_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/summaries",
                json={
                    "session_id": str(session_id),
                    "attendance_status": "attended",
                    "administrative_notes": "Reviewed sleep hygiene tracking and scheduled subsequent check-in.",
                    "action_items": ["Keep regular wake times"],
                    "recommended_next_interval_days": 14,
                },
            )
            assert valid_res.status_code == 201, valid_res.text
            assert valid_res.json()["data"]["attendance_status"] == "attended"

            # 2. Prohibited clinical diagnosis or ICD code rejected with 422
            invalid_res = api_client.post(
                f"/api/v1/engagements/relationships/{rel.id}/summaries",
                json={
                    "session_id": str(uuid.uuid4()),
                    "attendance_status": "attended",
                    "administrative_notes": "Client diagnosed with F41.1 generalized anxiety disorder. Psychotherapy process notes recorded.",
                },
            )
            assert invalid_res.status_code == 422
            assert "prohibited clinical EHR terminology" in invalid_res.text
        finally:
            app.dependency_overrides.pop(get_current_principal, None)
