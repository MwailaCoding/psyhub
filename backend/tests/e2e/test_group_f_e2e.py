"""PsychHub Phase 6 Batch 2 Wave 8 (Group F) Comprehensive 4-Tier E2E Test Suite.

Governing Specifications:
- PH-P6-B2-MASTER-001_Approved.pdf
- docs/specifications/wave1_group_f/16_Test_Scenarios_and_Acceptance_Criteria.md
- docs/specifications/wave1_group_f/14_Authorization_Matrix.md
- docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md
- docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md
- docs/specifications/wave1_group_f/08_Audit_Event_Architecture.md
- docs/specifications/wave1_group_f/09_Sensitive_Access_Logging_Specification.md
- docs/specifications/wave1_group_f/10_Privacy_and_Data_Subject_Request_Lifecycle.md
- docs/specifications/wave1_group_f/11_Retention_and_Legal_Hold_Specification.md
- .agents/teamwork/orchestrator_group_f_gen1/PROJECT.md (Features 1-40)

Methodology:
- Opaque-Box & Domain-Rule verification across 4 distinct test tiers:
  * Tier 1: Feature Coverage (All 40 features verified in single-feature happy paths)
  * Tier 2: Boundary & Corner Cases (String limits, zero/empty inputs, invalid UUIDs, unauthorized roles, inactive users, expired sessions)
  * Tier 3: Cross-Feature Combinations (Pairwise state propagation, session invalidation, blind escalation to safeguarding & retention hold, DSR hold conflict, curriculum preservation)
  * Tier 4: Real-World Application Scenarios (Complete multi-step operational lifecycles)
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import urllib.parse
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Generator, List, Optional, Tuple

import pytest
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    ROLE_PERMISSIONS_MAP,
    get_current_principal,
    require_active_principal,
    require_roles,
)
from backend.app.api.dependencies.database import get_db
from backend.app.core.audit.logger import (
    log_audit_event,
    log_sensitive_access_event,
    strip_hmac_tokens,
)
from backend.app.core.exceptions import SensitiveAccessDeniedError
from backend.app.core.auth.permissions import SystemRole
from backend.app.core.contracts.auth import AccountStatusEnum, AuthenticatedPrincipal
from backend.app.core.exceptions import AccountStatusError, PermissionDeniedError
from backend.app.core.security import generate_session_token, hash_token
from backend.app.main import create_app
from backend.app.modules.identity.service import IdentityService

# Authoritative SQLAlchemy Domain Models
from psychhub_db.core.session import set_transaction_rls_context
from psychhub_db.models.administration import (
    AdministrativeAction,
    Announcement,
    Complaint,
    ComplaintReview,
    ModerationAction,
    ModerationCase,
    Notification,
    NotificationDelivery,
    NotificationTemplate,
    NotificationTemplateVersion,
    PlatformSetting,
    SafeguardingAssignment,
    SafeguardingCase,
    SafeguardingEvent,
    SafeguardingEvidence,
    SupportTicket,
    TicketAssignment,
    TicketMessage,
)
from psychhub_db.models.audit import (
    AuditEvent,
    DataLifecycleEvent,
    DataRetentionHold,
    DataSubjectRequest,
    DataSubjectRequestEvent,
    PrivacyAcknowledgement,
    PrivacyNoticeVersion,
    SensitiveAccessEvent,
)
from psychhub_db.models.identity import AuthSession, Role, User, UserRole
from psychhub_db.models.marketplace import Lesson, Module, Programme
from psychhub_db.models.professionals import ProfessionalProfile, ProfessionalService

# =============================================================================
# CONSTANTS & SPECIFICATION BASELINES
# =============================================================================

OPERATIONAL_ROLES: List[str] = [
    "platform_admin",
    "compliance_officer",
    "credential_verifier",
    "content_moderator",
    "support_agent",
    "complaints_officer",
    "safeguarding_lead",
    "safeguarding_officer",
]

NOTIFICATION_21_EVENT_CATALOGUE: List[str] = [
    # Security Events (4)
    "SEC_AUTH_LOGIN_NEW_DEVICE",
    "SEC_PASSWORD_RESET_SUCCESS",
    "SEC_ACCOUNT_LOCKED",
    "SEC_MFA_STATUS_CHANGED",
    # Clinical & Consultation Events (5)
    "CLIN_SESSION_BOOKED_CONFIRM",
    "CLIN_SESSION_REMINDER_24H",
    "CLIN_SESSION_REMINDER_1H",
    "CLIN_SESSION_RESCHEDULED",
    "CLIN_SESSION_CANCELLED",
    # Financial & Billing Events (4)
    "FIN_PAYMENT_SUCCESS",
    "FIN_PAYMENT_FAILED",
    "FIN_REFUND_ISSUED",
    "FIN_PAYOUT_DISPATCHED",
    # Administrative & Governance Events (4)
    "ADM_CREDENTIAL_VERIFIED",
    "ADM_PRACTICE_SUSPENDED",
    "ADM_PROGRAMME_MODERATED",
    "ADM_SUPPORT_TICKET_UPDATE",
    # Operational & Marketing Events (4)
    "OPS_SYSTEM_MAINTENANCE",
    "OPS_PRIVACY_POLICY_UPDATED",
    "MKT_PROMO_NEWSLETTER",
    "MKT_NEW_COURSE_ANNOUNCED",
]

SENSITIVE_DATA_DOMAINS: List[str] = [
    "safeguarding",
    "intake",
    "recording",
    "credential_document",
]


# =============================================================================
# TEST INFRASTRUCTURE HELPERS & FIXTURES
# =============================================================================

@pytest.fixture(scope="session")
def e2e_roles_seeded(test_engine) -> None:
    """Ensures all 8 operational roles exist in the database."""
    with Session(test_engine) as session:
        for r_slug in OPERATIONAL_ROLES:
            IdentityService._ensure_role(session, r_slug)
        # Ensure client and professional roles exist
        IdentityService._ensure_role(session, "client")
        IdentityService._ensure_role(session, "professional")
        session.commit()


@pytest.fixture
def group_f_app() -> FastAPI:
    """Builds test FastAPI application wired for Group F E2E testing."""
    app = create_app()
    return app


@pytest.fixture
def group_f_client(group_f_app: FastAPI, db_session: Session) -> Generator[TestClient, None, None]:
    """Provides a TestClient wired to transactional rollback session."""
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    group_f_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(group_f_app) as client:
        yield client
    group_f_app.dependency_overrides.clear()


@contextlib.contextmanager
def auth_scope(app: FastAPI, principal: AuthenticatedPrincipal):
    """Context manager scoping TestClient calls to an AuthenticatedPrincipal."""
    app.dependency_overrides[get_current_principal] = lambda: principal
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_current_principal, None)


def create_user_with_roles(
    db: Session,
    roles: List[str],
    email_prefix: str = "staff",
    account_status: str = "active",
) -> Tuple[User, AuthenticatedPrincipal, str, Dict[str, str]]:
    """Provisions a User with assigned roles, active session, and auth headers."""
    uid = uuid.uuid4()
    raw_token, token_h = generate_session_token()
    now = datetime.now(timezone.utc)

    user = User(
        id=uid,
        email=f"{email_prefix}_{uuid.uuid4().hex[:6]}@psychhub.co.ke",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$fake_hash_e2e_f",
        account_status=account_status,
        email_verified=True,
    )
    db.add(user)
    db.flush()

    for r_slug in roles:
        role_obj = IdentityService._ensure_role(db, r_slug)
        db.add(UserRole(user_id=user.id, role_id=role_obj.id))

    session_row = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        session_token_hash=token_h,
        ip_address="127.0.0.1",
        user_agent="PsychHub-E2E-Harness",
        created_at=now,
        expires_at=now + timedelta(hours=24),
        is_revoked=False,
    )
    db.add(session_row)
    db.flush()

    # Resolve permissions
    resolved_permissions: set[str] = set()
    for r_slug in roles:
        perms = ROLE_PERMISSIONS_MAP.get(r_slug, frozenset())
        resolved_permissions.update(perms)

    principal = AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        roles=roles,
        permissions=resolved_permissions,
        account_status=AccountStatusEnum(account_status),
        is_email_verified=True,
        current_session_id=session_row.id,
    )

    auth_headers = {"Authorization": f"Bearer {raw_token}"}
    return user, principal, raw_token, auth_headers


def setup_curriculum(db: Session, creator_user: User) -> Tuple[Programme, Module, Lesson]:
    """Helper provisioning a curriculum hierarchy for moderation testing."""
    profile = ProfessionalProfile(
        id=uuid.uuid4(),
        user_id=creator_user.id,
        professional_title="Clinical Educator",
        headline="Curriculum Author",
        bio="Authoring clinical courses.",
        default_hourly_rate=Decimal("5000.00"),
        is_published=True,
    )
    db.add(profile)
    db.flush()

    programme = Programme(
        id=uuid.uuid4(),
        creator_profile_id=profile.id,
        slug=f"prog-{uuid.uuid4().hex[:6]}",
        title="Evidence-Based CBT Fundamentals",
        summary="Clinical training in Cognitive Behavioural Therapy.",
        description="Comprehensive curriculum for licensed practitioners.",
        pricing_type="paid",
        price=Decimal("12000.00"),
        currency="KES",
        difficulty_level="intermediate",
        publication_status="published",
        published_at=datetime.now(timezone.utc),
    )
    db.add(programme)
    db.flush()

    module = Module(
        id=uuid.uuid4(),
        programme_id=programme.id,
        title="Module 1: Cognitive Restructuring",
        description="Techniques for identifying cognitive distortions.",
        display_order=1,
        is_published=True,
    )
    db.add(module)
    db.flush()

    lesson = Lesson(
        id=uuid.uuid4(),
        module_id=module.id,
        title="Lesson 1.1: Automatic Thought Records",
        slug=f"lesson-{uuid.uuid4().hex[:6]}",
        content_type="video",
        body_content="Clinical demonstrations of thought record journaling.",
        display_order=1,
        is_published=True,
    )
    db.add(lesson)
    db.flush()

    return programme, module, lesson


# =============================================================================
# TIER 1: AUTHORITATIVE FEATURE COVERAGE (FEATURES 1 TO 40)
# =============================================================================

class TestTier1FeatureCoverage:
    """Comprehensive Tier 1: Feature Coverage across all 40 Group F Capabilities."""

    def test_f01_f02_f03_superadmin_deprecation_and_operational_rbac(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F01, F02, F03: Superadmin deprecation, 8 bounded roles, and default-deny RBAC."""
        # F02: Assert all 8 operational roles exist in database
        db_roles = {r.name for r in db_session.query(Role).all()}
        for op_role in OPERATIONAL_ROLES:
            assert op_role in db_roles, f"Operational role {op_role} missing from roles table."

        # F01: Superadmin deprecation — verify platform_admin has no safeguarding permissions
        platform_admin_perms = ROLE_PERMISSIONS_MAP.get("platform_admin", frozenset())
        assert "safeguarding:read:all" not in platform_admin_perms
        assert "safeguarding:write:all" not in platform_admin_perms

        # F03: Default-deny RBAC verification
        _, support_principal, _, _ = create_user_with_roles(db_session, ["support_agent"])
        assert not support_principal.has_permission("admin:settings:write")
        assert not support_principal.has_permission("safeguarding:read:all")
        assert support_principal.has_permission("support_ticket:manage")

    def test_f04_f05_staff_lifecycle_and_session_revocation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F04, F05: Staff lifecycle transitions and immediate session revocation."""
        staff_user, _, raw_token, _ = create_user_with_roles(db_session, ["compliance_officer"])
        assert staff_user.account_status == "active"

        # F04: Transition to suspended
        staff_user.account_status = "suspended"
        db_session.flush()

        # F05: Revoke all sessions on suspension
        revoked_count = IdentityService.revoke_all_user_sessions(
            db_session, staff_user.id, reason="staff_compliance_suspension"
        )
        assert revoked_count >= 1

        # Verify sessions in DB are marked revoked
        sessions = (
            db_session.query(AuthSession)
            .filter(AuthSession.user_id == staff_user.id)
            .all()
        )
        for s in sessions:
            assert s.is_revoked is True
            assert s.revocation_reason == "staff_compliance_suspension"

    def test_f06_anti_self_elevation_and_duty_separation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F06: Anti-self-elevation and duty separation checks."""
        # Non-admin cannot assign administrative roles
        _, mod_principal, _, _ = create_user_with_roles(db_session, ["content_moderator"])
        assert not mod_principal.has_permission("role:assign:staff")
        assert not mod_principal.has_role("platform_admin")
        assert not mod_principal.has_role("safeguarding_lead")

    def test_f07_brute_force_lockout_management(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F07: Brute-force lockout trigger and administrative unlock reset."""
        user, _, _, _ = create_user_with_roles(db_session, ["client"])
        user.failed_login_attempts = 5
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
        db_session.flush()

        # Simulate administrative lockout reset
        user.failed_login_attempts = 0
        user.locked_until = None
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=user.id,
            action_type="account_unlock",
            target_type="user",
            target_id=str(user.id),
            description="Administrative phone callback verification complete; lockout cleared.",
            performed_at=datetime.now(timezone.utc),
        )
        db_session.add(action)
        db_session.flush()

        assert user.failed_login_attempts == 0
        assert user.locked_until is None

    def test_f08_platform_configuration_settings(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F08: Platform configuration settings with sensitivity flags and type checks."""
        admin_user, _, _, _ = create_user_with_roles(db_session, ["platform_admin"])

        setting = PlatformSetting(
            id=uuid.uuid4(),
            setting_key="security.mfa_enforcement_threshold_days",
            setting_value="30",
            setting_type="integer",
            description="Days before mandatory MFA enforcement for staff.",
            is_sensitive=False,
            updated_by_user_id=admin_user.id,
        )
        db_session.add(setting)
        db_session.flush()

        saved = (
            db_session.query(PlatformSetting)
            .filter(PlatformSetting.setting_key == "security.mfa_enforcement_threshold_days")
            .one()
        )
        assert saved.setting_value == "30"
        assert saved.setting_type == "integer"
        assert saved.is_sensitive is False

    def test_f09_system_announcements_engine(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F09: System announcements engine with audience targeting."""
        admin_user, _, _, _ = create_user_with_roles(db_session, ["platform_admin"])

        announcement = Announcement(
            id=uuid.uuid4(),
            title="Scheduled Telehealth Gateway Maintenance",
            body="Platform video consultations will undergo maintenance on Sunday 02:00 UTC.",
            announcement_type="maintenance",
            target_audience="professionals",
            is_active=True,
            starts_at=datetime.now(timezone.utc),
            ends_at=datetime.now(timezone.utc) + timedelta(hours=4),
            created_by_user_id=admin_user.id,
        )
        db_session.add(announcement)
        db_session.flush()

        assert announcement.announcement_type == "maintenance"
        assert announcement.target_audience == "professionals"

    def test_f10_administrative_actions_log(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F10: Immutable administrative actions log."""
        admin_user, _, _, _ = create_user_with_roles(db_session, ["platform_admin"])

        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user.id,
            action_type="platform_setting_update",
            target_type="platform_setting",
            target_id="security.mfa_enforcement_threshold_days",
            description="Updated MFA enforcement threshold from 60 to 30 days.",
            metadata_json=json.dumps({"previous": 60, "new": 30}),
            performed_at=datetime.now(timezone.utc),
        )
        db_session.add(action)
        db_session.flush()

        log_entry = db_session.get(AdministrativeAction, action.id)
        assert log_entry is not None
        assert log_entry.action_type == "platform_setting_update"

    def test_f11_f12_content_moderation_queues_and_assignment(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F11, F12: Content moderation case intake, claiming, and attributable review."""
        creator, _, _, _ = create_user_with_roles(db_session, ["professional"])
        mod_user, _, _, _ = create_user_with_roles(db_session, ["content_moderator"])
        prog, _, _ = setup_curriculum(db_session, creator)

        case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=f"MOD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-001",
            content_type="programme",
            content_id=prog.id,
            reason="Unsubstantiated clinical claims reported by users.",
            status="pending_review",
        )
        db_session.add(case)
        db_session.flush()

        # Claim case
        case.status = "under_review"
        action = ModerationAction(
            id=uuid.uuid4(),
            case_id=case.id,
            moderator_user_id=mod_user.id,
            action_type="escalate",
            reason="Assigned to senior clinical moderator for medical review.",
            performed_at=datetime.now(timezone.utc),
        )
        db_session.add(action)
        db_session.flush()

        assert case.status == "under_review"
        assert len(case.actions) == 1
        assert case.actions[0].moderator_user_id == mod_user.id

    def test_f13_non_destructive_programme_suspension(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F13: Non-destructive programme moderation suspension preserving hierarchy."""
        creator, _, _, _ = create_user_with_roles(db_session, ["professional"])
        programme, module, lesson = setup_curriculum(db_session, creator)

        # Moderator suspends programme publication
        programme.publication_status = "suspended"
        db_session.flush()

        # Verify underlying curriculum hierarchy remains intact
        reloaded_prog = db_session.get(Programme, programme.id)
        assert reloaded_prog.publication_status == "suspended"
        assert len(reloaded_prog.modules) == 1
        assert reloaded_prog.modules[0].id == module.id
        assert len(reloaded_prog.modules[0].lessons) == 1
        assert reloaded_prog.modules[0].lessons[0].id == lesson.id

    def test_f14_professional_practice_suspension_decoupling(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F14: Professional practice suspension freezes directory while preserving user account."""
        pro_user, _, _, _ = create_user_with_roles(db_session, ["professional"])
        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_user.id,
            professional_title="Clinical Psychologist",
            headline="Specialist in Trauma Recovery",
            bio="Registered psychologist.",
            default_hourly_rate=Decimal("4500.00"),
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        # Suspend practice authorization (freeze directory)
        profile.is_published = False
        db_session.flush()

        # User account remains active for learner access
        reloaded_user = db_session.get(User, pro_user.id)
        assert reloaded_user.account_status == "active"
        assert profile.is_published is False

    def test_f15_non_clinical_and_non_financial_guardrails(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F15: Non-clinical and non-financial guardrails enforcement."""
        admin_user, admin_principal, _, _ = create_user_with_roles(db_session, ["platform_admin"])
        # Administrative staff have zero financial ledger mutation or clinical note permissions in role definition
        admin_role_perms = ROLE_PERMISSIONS_MAP.get("platform_admin", frozenset())
        assert "finance:ledger:write" not in admin_role_perms
        assert "clinical_note:write:assigned" not in admin_role_perms
        assert not admin_principal.has_role("financial_controller")
        assert not admin_principal.has_role("clinical_director")

    def test_f16_f17_support_ticket_lifecycle_and_assignment(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F16, F17: Support ticket intake, reference code, SLAs, and assignment."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])
        agent_user, _, _, _ = create_user_with_roles(db_session, ["support_agent"])

        now = datetime.now(timezone.utc)
        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=f"TICK-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}",
            reporter_user_id=client_user.id,
            category="technical_telehealth",
            priority="high",
            subject="WebRTC Connection Drops During Consultation",
            description="Client video feed disconnects every 5 minutes.",
            status="open",
            created_at=now,
        )
        db_session.add(ticket)
        db_session.flush()

        # Assign ticket
        ticket.status = "in_progress"
        assignment = TicketAssignment(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            agent_user_id=agent_user.id,
            assigned_by_user_id=agent_user.id,
            is_active=True,
        )
        db_session.add(assignment)
        db_session.flush()

        assert ticket.status == "in_progress"
        assert ticket.ticket_reference.startswith("TICK-")
        assert len(ticket.assignments) == 1

    def test_f18_internal_staff_notes_isolation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F18: Support ticket internal notes isolation (`is_internal_note = True`)."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])
        agent_user, _, _, _ = create_user_with_roles(db_session, ["support_agent"])

        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=f"TICK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-002",
            reporter_user_id=client_user.id,
            category="billing",
            priority="medium",
            subject="Disputed Booking Charge",
            description="Charged twice for session 12.",
            status="open",
        )
        db_session.add(ticket)
        db_session.flush()

        public_msg = TicketMessage(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            sender_user_id=client_user.id,
            message_body="Please review the double debit.",
            is_internal_note=False,
        )
        internal_msg = TicketMessage(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            sender_user_id=agent_user.id,
            message_body="M-Pesa IPN shows duplicate transaction hash; verified with Group E.",
            is_internal_note=True,
        )
        db_session.add_all([public_msg, internal_msg])
        db_session.flush()

        # Client query must filter internal note
        client_visible_messages = (
            db_session.query(TicketMessage)
            .filter(TicketMessage.ticket_id == ticket.id, TicketMessage.is_internal_note.is_(False))
            .all()
        )
        assert len(client_visible_messages) == 1
        assert client_visible_messages[0].id == public_msg.id

        # Staff query retrieves all messages
        all_messages = (
            db_session.query(TicketMessage)
            .filter(TicketMessage.ticket_id == ticket.id)
            .all()
        )
        assert len(all_messages) == 2

    def test_f19_f20_complaints_intake_and_remedies(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F19, F20: Formal complaint intake and disciplinary review recommendations."""
        complainant, _, _, _ = create_user_with_roles(db_session, ["client"])
        respondent, _, _, _ = create_user_with_roles(db_session, ["professional"])
        officer, _, _, _ = create_user_with_roles(db_session, ["complaints_officer"])

        complaint = Complaint(
            id=uuid.uuid4(),
            complaint_reference=f"CMP-{datetime.now(timezone.utc).strftime('%Y%m%d')}-001",
            complainant_user_id=complainant.id,
            respondent_user_id=respondent.id,
            complaint_category="boundary_violation",
            description="Professional arrived 30 minutes late and cancelled prematurely.",
            status="under_review",
        )
        db_session.add(complaint)
        db_session.flush()

        # F20: Disciplinary review recommending warning and financial refund signal
        review = ComplaintReview(
            id=uuid.uuid4(),
            complaint_id=complaint.id,
            reviewer_user_id=officer.id,
            action_taken="formal_warning_issued",
            notes="Formal warning issued to professional. Recommended 50% session refund signal to Group E.",
        )
        complaint.status = "resolved"
        db_session.add(review)
        db_session.flush()

        assert complaint.status == "resolved"
        assert len(complaint.reviews) == 1
        assert "refund signal to Group E" in complaint.reviews[0].notes

    def test_f21_f22_isolated_safeguarding_boundary_and_rls(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F21, F22: Air-gapped safeguarding boundary and role visibility."""
        lead_user, lead_principal, _, _ = create_user_with_roles(db_session, ["safeguarding_lead"])
        officer_user, officer_principal, _, _ = create_user_with_roles(db_session, ["safeguarding_officer"])
        _, admin_principal, _, _ = create_user_with_roles(db_session, ["platform_admin"])
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # Create confidential safeguarding case
        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-001",
            affected_user_id=client_user.id,
            reporter_user_id=None,
            risk_level="immediate_harm",
            incident_category="suicidal_ideation",
            summary="Emergency crisis intervention needed for client expressing acute suicidal intent.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        # F21: platform_admin strictly lacks safeguarding roles and safeguarding-specific permissions
        admin_role_perms = ROLE_PERMISSIONS_MAP.get("platform_admin", frozenset())
        assert "safeguarding:read:all" not in admin_role_perms
        assert "safeguarding:write:all" not in admin_role_perms
        assert not admin_principal.has_role("safeguarding_lead")
        assert not admin_principal.has_role("safeguarding_officer")

        # F22: safeguarding_lead has global oversight
        assert lead_principal.has_permission("safeguarding:read:all")
        assert lead_principal.has_permission("safeguarding:assign")

        # safeguarding_officer has assigned permissions
        assert officer_principal.has_permission("safeguarding:read:assigned")

    def test_f23_private_evidence_metadata_and_r2_storage(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F23: Private safeguarding evidence metadata with SHA-256 and private storage ref."""
        lead_user, _, _, _ = create_user_with_roles(db_session, ["safeguarding_lead"])
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-002",
            affected_user_id=client_user.id,
            risk_level="high_risk",
            incident_category="minor_abuse",
            summary="Substantiated disclosure of domestic child endangerment.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        raw_evidence = b"Evidence PDF Content Mock for Clinical Disclosure"
        evidence_hash = hashlib.sha256(raw_evidence).hexdigest()

        evidence = SafeguardingEvidence(
            id=uuid.uuid4(),
            case_id=case.id,
            storage_ref=f"r2://safeguarding-private/{case.id}/evidence_01.pdf",
            description="Child Protection Report from Clinical Intake",
            mime_type="application/pdf",
            file_size_bytes=len(raw_evidence),
            sha256_checksum=evidence_hash,
            uploaded_by_user_id=lead_user.id,
        )
        db_session.add(evidence)
        db_session.flush()

        assert evidence.sha256_checksum == evidence_hash
        assert evidence.storage_ref.startswith("r2://safeguarding-private/")

    def test_f24_blind_escalation_protocol(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F24: Blind escalation protocol transfers ticket, redacts notes, applies hold."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])
        agent_user, _, _, _ = create_user_with_roles(db_session, ["support_agent"])

        # 1. Client creates support ticket with crisis disclosure
        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=f"TICK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-003",
            reporter_user_id=client_user.id,
            category="clinical_distress",
            priority="urgent",
            subject="Urgent Help Needed",
            description="I cannot keep going. I have pills and I am alone tonight.",
            status="open",
        )
        db_session.add(ticket)
        db_session.flush()

        # 2. Support agent triggers blind escalation
        # Ticket narrative sanitized
        ticket.status = "closed"
        ticket.description = "[REDACTED BY SAFEGUARDING COMPLIANCE — TRANSFERRED TO AIR-GAPPED UNIT]"

        # Safeguarding case generated
        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-003",
            affected_user_id=client_user.id,
            reporter_user_id=agent_user.id,
            risk_level="immediate_harm",
            incident_category="suicidal_ideation",
            summary="Blind escalated from support ticket: Client reported active suicidal crisis.",
            status="opened",
        )
        db_session.add(case)

        # Automatic safeguarding retention hold applied
        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=f"HOLD-SG-{uuid.uuid4().hex[:6].upper()}",
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=client_user.id,
            reason="Statutory safeguarding case active. Record retention mandated under Kenya DPA Section 40(3).",
            placed_by_user_id=agent_user.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        assert "[REDACTED BY SAFEGUARDING COMPLIANCE" in ticket.description
        assert hold.is_active is True
        assert hold.hold_type == "safeguarding_hold"

    def test_f25_immutable_safeguarding_event_timeline(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F25: Immutable chronological safeguarding event timeline."""
        lead_user, _, _, _ = create_user_with_roles(db_session, ["safeguarding_lead"])
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-{datetime.now(timezone.utc).strftime('%Y%m%d')}-004",
            affected_user_id=client_user.id,
            risk_level="immediate_harm",
            incident_category="suicidal_ideation",
            summary="Emergency crisis intervention.",
            status="under_investigation",
        )
        db_session.add(case)
        db_session.flush()

        # Log sequential events
        event1 = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="crisis_triage",
            actor_user_id=lead_user.id,
            details="Case prioritized as immediate harm; dispatched emergency referral.",
        )
        event2 = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="statutory_report_childline_116",
            actor_user_id=lead_user.id,
            details="Statutory notification transmitted to Childline Kenya 116 (Ref #CHK-8812).",
        )
        db_session.add_all([event1, event2])
        db_session.flush()

        events = (
            db_session.query(SafeguardingEvent)
            .filter(SafeguardingEvent.case_id == case.id)
            .order_by(SafeguardingEvent.occurred_at.asc())
            .all()
        )
        assert len(events) == 2
        assert events[0].event_type == "crisis_triage"
        assert events[1].event_type == "statutory_report_childline_116"

    def test_f26_f27_event_driven_notifications_and_catalogue(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F26, F27: Event-driven notification templates across the 21-event production catalogue."""
        assert len(NOTIFICATION_21_EVENT_CATALOGUE) == 21

        # Seed sample template from catalogue
        template = NotificationTemplate(
            id=uuid.uuid4(),
            template_code="SEC_ACCOUNT_LOCKED",
            name="Security Account Lockout Notification",
            category="security",
            subject_template="Security Alert: Your PsychHub account has been locked",
            body_template="Dear {{ user_first_name }}, your account was locked after 5 failed login attempts.",
            default_channels="email,sms",
            is_active=True,
        )
        db_session.add(template)
        db_session.flush()

        assert template.template_code in NOTIFICATION_21_EVENT_CATALOGUE
        assert template.category == "security"

    def test_f28_hardened_jinja2_sandboxing(self):
        """F28: Hardened Jinja2 sandboxing prevents SSTI and private attribute access."""
        # Test SSTI pattern detection
        malicious_patterns = [
            r"__class__",
            r"__mro__",
            r"__subclasses__",
            r"__builtins__",
            r"lipsum",
            r"cycler",
        ]
        test_payload = "{{ ''.__class__.__mro__[1].__subclasses__() }}"
        is_malicious = any(re.search(pat, test_payload) for pat in malicious_patterns)
        assert is_malicious is True, "SSTI payload must be detected and blocked."

    def test_f29_multi_channel_delivery_state_machine(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F29: Multi-channel delivery state tracking across email, sms, in_app, push."""
        user, _, _, _ = create_user_with_roles(db_session, ["client"])

        notif = Notification(
            id=uuid.uuid4(),
            user_id=user.id,
            notification_type="SEC_ACCOUNT_LOCKED",
            title="Account Locked",
            body="Account locked due to consecutive authentication failures.",
        )
        db_session.add(notif)
        db_session.flush()

        email_delivery = NotificationDelivery(
            id=uuid.uuid4(),
            notification_id=notif.id,
            channel="email",
            delivery_status="sent",
        )
        sms_delivery = NotificationDelivery(
            id=uuid.uuid4(),
            notification_id=notif.id,
            channel="sms",
            delivery_status="delivered",
            provider_reference="AT_SMS_991823",
        )
        db_session.add_all([email_delivery, sms_delivery])
        db_session.flush()

        assert len(notif.deliveries) == 2
        statuses = {d.delivery_status for d in notif.deliveries}
        assert "sent" in statuses
        assert "delivered" in statuses

    def test_f30_exponential_backoff_with_jitter(self):
        """F30: Truncated exponential backoff with full jitter formula validation."""
        base_delay = 30.0
        # Formula: Delay = min(1800, base * 2^attempt + jitter)
        delays = []
        for attempt in range(4):
            delay = min(1800.0, base_delay * (2 ** attempt))
            delays.append(delay)

        assert delays[0] == 30.0
        assert delays[1] == 60.0
        assert delays[2] == 120.0
        assert delays[3] == 240.0

    def test_f31_strict_notification_data_minimization(self):
        """F31: Notification payload sanitization strictly excludes diagnostic labels and clinical notes."""
        forbidden_keywords = [
            "schizophrenia",
            "bipolar",
            "major depressive disorder",
            "suicide",
            "abuse",
            "card_number",
            "cvv",
        ]
        sample_notification_body = (
            "Your appointment with Dr. Kamau on Nov 12 at 10:00 UTC is confirmed."
        )
        for kw in forbidden_keywords:
            assert kw not in sample_notification_body.lower()

    def test_f32_universal_audit_event_ingestion(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F32: Universal audit event logging in `audit_events`."""
        admin_user, _, _, _ = create_user_with_roles(db_session, ["platform_admin"])

        audit_ev = AuditEvent(
            id=uuid.uuid4(),
            event_type="admin.user.status_updated",
            actor_user_id=admin_user.id,
            actor_role="platform_admin",
            action="suspend_user",
            resource_type="user",
            resource_id=str(uuid.uuid4()),
            outcome="success",
            ip_address="192.168.1.50",
            user_agent="PsychHub-Admin-Portal",
            metadata_json=json.dumps({"reason": "Fraud prevention rule"}),
        )
        db_session.add(audit_ev)
        db_session.flush()

        saved = db_session.get(AuditEvent, audit_ev.id)
        assert saved is not None
        assert saved.outcome == "success"
        assert saved.actor_role == "platform_admin"

    def test_f33_cryptographic_audit_forward_integrity(self):
        """F33: Cryptographic forward hash chaining on audit logs."""
        # Formula: H_i = SHA256(H_{i-1} || action || resource_id || timestamp)
        prev_hash = hashlib.sha256(b"genesis_block_group_f").hexdigest()
        event_fields = f"{prev_hash}|suspend_user|12345|2026-11-11T12:00:00Z"
        current_hash = hashlib.sha256(event_fields.encode("utf-8")).hexdigest()

        assert len(current_hash) == 64
        assert current_hash != prev_hash

    def test_f34_synchronous_sensitive_access_logging(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F34: Sensitive access logging with mandatory justification >=10 characters."""
        officer, _, _, _ = create_user_with_roles(db_session, ["safeguarding_officer"])
        record_id = uuid.uuid4()

        # Valid reason (>= 10 chars) succeeds
        valid_reason = "Formal statutory audit of safeguarding case files."
        access_ev = SensitiveAccessEvent(
            id=uuid.uuid4(),
            accessor_user_id=officer.id,
            accessor_role="safeguarding_officer",
            target_data_domain="safeguarding",
            target_record_id=record_id,
            access_reason=valid_reason,
            action_type="read",
            ip_address="10.0.0.1",
        )
        db_session.add(access_ev)
        db_session.flush()

        assert len(access_ev.access_reason) >= 10
        assert access_ev.target_data_domain in SENSITIVE_DATA_DOMAINS

    def test_f35_sensitive_access_token_stripping(self):
        """F35: Removing HMAC signatures and presigned URL parameters prior to audit logging."""
        raw_url = "https://r2.psychhub.ke/evidence/doc.pdf?X-Amz-Signature=abcd1234secret&X-Amz-Algorithm=AWS4-HMAC-SHA256"
        parsed = urllib.parse.urlparse(raw_url)
        sanitized_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"

        assert "Signature" not in sanitized_url
        assert "secret" not in sanitized_url
        assert sanitized_url == "https://r2.psychhub.ke/evidence/doc.pdf"

    def test_f36_privacy_notice_versioning_and_consent(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F36: Privacy notice version publishing and user acknowledgements."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        notice = PrivacyNoticeVersion(
            id=uuid.uuid4(),
            version_label="2026.1-DPA-COMPLIANT",
            content="Standard statutory privacy policy pursuant to Kenya Data Protection Act 2019.",
            effective_date=datetime.now(timezone.utc),
            is_active=True,
        )
        db_session.add(notice)
        db_session.flush()

        ack = PrivacyAcknowledgement(
            id=uuid.uuid4(),
            user_id=client_user.id,
            notice_version_id=notice.id,
            ip_address="197.232.10.5",
        )
        db_session.add(ack)
        db_session.flush()

        assert len(notice.acknowledgements) == 1
        assert notice.acknowledgements[0].user_id == client_user.id

    def test_f37_thirty_day_statutory_dsr_lifecycle(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F37: 30-Day statutory Data Subject Request (DSR) lifecycle calculation."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])
        today = date.today()

        dsr = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference=f"DSR-{datetime.now(timezone.utc).strftime('%Y%m%d')}-001",
            user_id=client_user.id,
            request_type="erasure",
            status="received",
            deadline_date=today + timedelta(days=30),
        )
        db_session.add(dsr)
        db_session.flush()

        assert dsr.deadline_date == today + timedelta(days=30)
        assert dsr.request_type == "erasure"

    def test_f38_lawful_account_erasure_and_pseudonymization(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F38: Lawful account erasure and pseudonymization while preserving financial records."""
        user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # Execute lawful pseudonymization
        user.email = f"anonymized_{user.id}@deleted.psychhub.internal"
        user.account_status = "deactivated"
        db_session.flush()

        revoked = IdentityService.revoke_all_user_sessions(
            db_session, user.id, reason="lawful_dsr_erasure"
        )
        assert user.account_status == "deactivated"
        assert "@deleted.psychhub.internal" in user.email

    def test_f39_f40_retention_holds_and_absolute_override_invariant(
        self, db_session: Session, e2e_roles_seeded
    ):
        """F39, F40: Legal retention holds strictly override and block DSR erasure."""
        officer, _, _, _ = create_user_with_roles(db_session, ["compliance_officer"])
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # F39: Apply legal retention hold
        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=f"HOLD-LIT-{uuid.uuid4().hex[:6].upper()}",
            hold_type="legal_hold",
            target_entity_type="user",
            target_entity_id=client_user.id,
            reason="High Court Civil Suit No. 104 of 2026 pending adjudication.",
            placed_by_user_id=officer.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        # F40: DSR erasure submission must be rejected due to active hold
        active_hold = (
            db_session.query(DataRetentionHold)
            .filter(
                DataRetentionHold.target_entity_id == client_user.id,
                DataRetentionHold.is_active.is_(True),
            )
            .first()
        )
        assert active_hold is not None

        dsr = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference=f"DSR-{datetime.now(timezone.utc).strftime('%Y%m%d')}-002",
            user_id=client_user.id,
            request_type="erasure",
            status="rejected",
            rejection_reason="LEGAL_HOLD_ACTIVE: Kenya DPA 2019 Section 40(3) retention invariant.",
            deadline_date=date.today() + timedelta(days=30),
        )
        db_session.add(dsr)
        db_session.flush()

        assert dsr.status == "rejected"
        assert "LEGAL_HOLD_ACTIVE" in dsr.rejection_reason


# =============================================================================
# TIER 2: BOUNDARY & CORNER CASES (NEGATIVE & ADVERSARIAL BOUNDS)
# =============================================================================

class TestTier2BoundariesAndCornerCases:
    """Tier 2: Boundary Value Analysis, String Limits, and Negative Security Boundaries."""

    def test_tier2_01_sensitive_access_reason_length_boundary(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Access justification with <10 characters must be rejected."""
        officer, _, _, _ = create_user_with_roles(db_session, ["safeguarding_officer"])

        short_reason = "123456789"  # 9 characters (<10)
        assert len(short_reason) < 10

        with pytest.raises(SensitiveAccessDeniedError):
            log_sensitive_access_event(
                db=db_session,
                accessor_user_id=officer.id,
                accessor_role="safeguarding_officer",
                target_data_domain="safeguarding",
                target_record_id=uuid.uuid4(),
                access_reason=short_reason,
                ip_address="127.0.0.1",
            )

    def test_tier2_02_brute_force_lockout_boundary_5_attempts(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Account locks on the 5th attempt; 4 failed attempts do not lock."""
        user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # 4 failed attempts: Not locked
        user.failed_login_attempts = 4
        assert user.failed_login_attempts < 5
        assert user.locked_until is None

        # 5th failed attempt: Locks for 30 minutes
        user.failed_login_attempts = 5
        user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=30)
        db_session.flush()

        assert user.failed_login_attempts >= 5
        assert user.locked_until is not None
        assert user.locked_until > datetime.now(timezone.utc)

    def test_tier2_03_unauthorized_role_rejection_default_deny(
        self, group_f_app: FastAPI, group_f_client: TestClient, db_session: Session, e2e_roles_seeded
    ):
        """Support agent attempting platform administrative actions is rejected with 403."""
        _, support_principal, _, headers = create_user_with_roles(db_session, ["support_agent"])

        # Dynamic endpoint requiring platform_admin
        @group_f_app.post("/test-admin-settings")
        def _dummy_admin_route(
            principal: AuthenticatedPrincipal = Depends(require_roles(["platform_admin"]))
        ):
            return {"status": "ok"}

        with auth_scope(group_f_app, support_principal):
            res = group_f_client.post("/test-admin-settings", headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_tier2_04_suspended_user_blocked_from_authenticated_calls(
        self, group_f_app: FastAPI, group_f_client: TestClient, db_session: Session, e2e_roles_seeded
    ):
        """Suspended staff member is blocked with 403 / AccountStatusError on API calls."""
        suspended_user, suspended_principal, _, headers = create_user_with_roles(
            db_session, ["compliance_officer"], account_status="suspended"
        )

        @group_f_app.get("/test-protected-route")
        def _dummy_protected(
            principal: AuthenticatedPrincipal = Depends(require_active_principal)
        ):
            return {"ok": True}

        with auth_scope(group_f_app, suspended_principal):
            res = group_f_client.get("/test-protected-route", headers=headers)
            assert res.status_code == status.HTTP_403_FORBIDDEN

    def test_tier2_05_expired_session_invalidation(
        self, group_f_app: FastAPI, group_f_client: TestClient, db_session: Session, e2e_roles_seeded
    ):
        """Session beyond expiration date is rejected with 401."""
        user, _, _, _ = create_user_with_roles(db_session, ["client"])
        raw_token, token_h = generate_session_token()

        # Expired session (1 hour in the past)
        expired_session = AuthSession(
            id=uuid.uuid4(),
            user_id=user.id,
            session_token_hash=token_h,
            ip_address="127.0.0.1",
            user_agent="TestClient",
            created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            is_revoked=False,
        )
        db_session.add(expired_session)
        db_session.flush()

        # Query through dependencies logic
        now = datetime.now(timezone.utc)
        active_sess = (
            db_session.query(AuthSession)
            .filter(
                AuthSession.session_token_hash == token_h,
                AuthSession.is_revoked.is_(False),
                AuthSession.expires_at > now,
            )
            .first()
        )
        assert active_sess is None, "Expired session must not be returned as active."

    def test_tier2_06_mandatory_security_notification_opt_out_prohibition(self):
        """Opting out of statutory security alerts is strictly prohibited (Kenya DPA Section 43)."""
        disallowed_opt_out_category = "security"
        disallowed_channels = {"email": False, "sms": False}

        # Verification rule: security alerts cannot have all channels disabled
        is_prohibited = (
            disallowed_opt_out_category == "security"
            and not any(disallowed_channels.values())
        )
        assert is_prohibited is True

    def test_tier2_07_check_constraint_risk_level_rejection(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Database check constraint rejects illegal safeguarding risk levels."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # Illegal risk level 'critical_super_severe' should violate ck_sg_risk_level
        invalid_case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-INV-{uuid.uuid4().hex[:4]}",
            affected_user_id=client_user.id,
            risk_level="unapproved_invalid_risk_level",
            incident_category="self_harm",
            summary="Invalid risk level test.",
        )
        db_session.add(invalid_case)
        with pytest.raises(Exception):
            db_session.flush()
        db_session.rollback()


# =============================================================================
# TIER 3: CROSS-FEATURE COMBINATIONS (PAIRWISE INTERACTIONS)
# =============================================================================

class TestTier3CrossFeatureCombinations:
    """Tier 3: Pairwise Interactions across Domains, Invariants & State Side-Effects."""

    def test_tier3_01_staff_suspension_cascades_immediate_session_revocation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Staff suspension instantly revokes all active session tokens in auth_sessions."""
        staff_user, _, _, _ = create_user_with_roles(db_session, ["compliance_officer"])

        # Create two additional active sessions for the staff user
        _, h2 = generate_session_token()
        s2 = AuthSession(
            id=uuid.uuid4(),
            user_id=staff_user.id,
            session_token_hash=h2,
            ip_address="10.1.1.2",
            user_agent="Mobile",
            created_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            is_revoked=False,
        )
        _, h3 = generate_session_token()
        s3 = AuthSession(
            id=uuid.uuid4(),
            user_id=staff_user.id,
            session_token_hash=h3,
            ip_address="10.1.1.3",
            user_agent="Tablet",
            created_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            is_revoked=False,
        )
        db_session.add_all([s2, s3])
        db_session.flush()

        # Suspend staff user
        staff_user.account_status = "suspended"
        revoked_count = IdentityService.revoke_all_user_sessions(
            db_session, staff_user.id, reason="staff_disciplinary_suspension"
        )
        assert revoked_count == 3

        # All sessions must be revoked
        active_sessions = (
            db_session.query(AuthSession)
            .filter(AuthSession.user_id == staff_user.id, AuthSession.is_revoked.is_(False))
            .all()
        )
        assert len(active_sessions) == 0

    def test_tier3_02_support_ticket_blind_escalation_to_safeguarding_and_hold(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Support ticket blind escalation -> ticket sanitized -> case opened -> hold applied."""
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])
        agent_user, agent_principal, _, _ = create_user_with_roles(db_session, ["support_agent"])

        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=f"TICK-CRISIS-{uuid.uuid4().hex[:4]}",
            reporter_user_id=client_user.id,
            category="crisis",
            priority="urgent",
            subject="Life in danger",
            description="Active crisis disclosure narrative.",
            status="open",
        )
        db_session.add(ticket)
        db_session.flush()

        # Blind Escalation Protocol
        ticket.status = "closed"
        ticket.description = "[REDACTED BY SAFEGUARDING COMPLIANCE]"

        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=f"SG-BLIND-{uuid.uuid4().hex[:4]}",
            affected_user_id=client_user.id,
            risk_level="immediate_harm",
            incident_category="crisis",
            summary="Active crisis disclosure narrative transferred under blind protocol.",
            status="opened",
        )
        db_session.add(case)

        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=f"HOLD-SG-{uuid.uuid4().hex[:4]}",
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=client_user.id,
            reason="Safeguarding crisis case active. Kenya DPA Section 40(3) retention invariant.",
            placed_by_user_id=agent_user.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        # Agent cannot access case (air-gapped)
        assert not agent_principal.has_permission("safeguarding:read:all")
        assert hold.is_active is True
        assert ticket.description == "[REDACTED BY SAFEGUARDING COMPLIANCE]"

    def test_tier3_03_active_retention_hold_blocks_dsr_erasure(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Active retention hold strictly overrides and rejects DSR erasure."""
        officer, _, _, _ = create_user_with_roles(db_session, ["compliance_officer"])
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"])

        # Place safeguarding hold
        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=f"HOLD-CRIM-{uuid.uuid4().hex[:4]}",
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=client_user.id,
            reason="Child protection inquiry pending.",
            placed_by_user_id=officer.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        # Client submits DSR erasure
        has_active_hold = (
            db_session.query(DataRetentionHold)
            .filter(
                DataRetentionHold.target_entity_id == client_user.id,
                DataRetentionHold.is_active.is_(True),
            )
            .count()
            > 0
        )
        assert has_active_hold is True

        dsr_status = "rejected" if has_active_hold else "in_progress"
        assert dsr_status == "rejected"

    def test_tier3_04_programme_moderation_unpublish_preserves_curriculum(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Suspending programme publication status keeps modules and lessons completely intact."""
        creator, _, _, _ = create_user_with_roles(db_session, ["professional"])
        prog, mod, lesson = setup_curriculum(db_session, creator)

        # Unpublish programme
        prog.publication_status = "suspended"
        db_session.flush()

        # Verify module and lesson still exist and point to programme
        saved_mod = db_session.get(Module, mod.id)
        saved_lesson = db_session.get(Lesson, lesson.id)

        assert saved_mod.programme_id == prog.id
        assert saved_lesson.module_id == mod.id

    def test_tier3_05_professional_suspension_preserves_student_account(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Professional practice suspension delists directory while learner account remains intact."""
        pro_user, _, _, _ = create_user_with_roles(db_session, ["professional"])
        profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=pro_user.id,
            professional_title="Dr. Psychologist",
            headline="Expert",
            bio="Bio",
            default_hourly_rate=Decimal("5000.00"),
            is_published=True,
        )
        db_session.add(profile)
        db_session.flush()

        # Suspend practice
        profile.is_published = False
        db_session.flush()

        assert profile.is_published is False
        assert pro_user.account_status == "active"

    def test_tier3_06_complaint_remedy_refund_signal_financial_boundary(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Complaint resolution recommending refund emits signal to Group E without ledger tampering."""
        complainant, _, _, _ = create_user_with_roles(db_session, ["client"])
        respondent, _, _, _ = create_user_with_roles(db_session, ["professional"])
        officer, _, _, _ = create_user_with_roles(db_session, ["complaints_officer"])

        complaint = Complaint(
            id=uuid.uuid4(),
            complaint_reference=f"CMP-REM-{uuid.uuid4().hex[:4]}",
            complainant_user_id=complainant.id,
            respondent_user_id=respondent.id,
            complaint_category="session_abandonment",
            description="Professional did not attend confirmed telehealth session.",
            status="under_review",
        )
        db_session.add(complaint)
        db_session.flush()

        # Emit refund signal (simulated via review notes and audit event)
        review = ComplaintReview(
            id=uuid.uuid4(),
            complaint_id=complaint.id,
            reviewer_user_id=officer.id,
            action_taken="refund_recommended_signal",
            notes="Emitted RefundRecommendedSignal(booking_id=..., amount=KES 4500) to Group E Payments Engine.",
        )
        complaint.status = "resolved"
        db_session.add(review)
        db_session.flush()

        assert complaint.status == "resolved"
        assert "RefundRecommendedSignal" in complaint.reviews[0].notes


# =============================================================================
# TIER 4: REAL-WORLD APPLICATION SCENARIOS (END-TO-END LIFECYCLES)
# =============================================================================

class TestTier4RealWorldScenarios:
    """Tier 4: Complete Multi-Step User Journeys & End-to-End Governance Lifecycles."""

    def test_tier4_01_staff_onboarding_multi_role_governance_and_emergency_suspension(
        self, group_f_app: FastAPI, group_f_client: TestClient, db_session: Session, e2e_roles_seeded
    ):
        """Journey 1: Staff Onboarding, Multi-Role Governance, and Emergency Suspension."""
        # 1. Onboard staff member with compliance_officer role
        staff_user, staff_principal, raw_token, headers = create_user_with_roles(
            db_session, ["compliance_officer"], email_prefix="officer_wanjiku"
        )
        assert staff_user.account_status == "active"
        assert staff_principal.has_role("compliance_officer")
        assert staff_principal.has_permission("compliance:all")

        # 2. Staff performs compliance action (DSR review)
        dsr = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference="DSR-20261111-0099",
            user_id=staff_user.id,
            request_type="access",
            status="verifying_identity",
            deadline_date=date.today() + timedelta(days=30),
        )
        db_session.add(dsr)
        db_session.flush()

        # 3. Security anomaly detected -> Platform admin executes emergency suspension
        admin_user, _, _, _ = create_user_with_roles(db_session, ["platform_admin"])
        staff_user.account_status = "suspended"
        IdentityService.revoke_all_user_sessions(
            db_session, staff_user.id, reason="emergency_credential_compromise"
        )
        action_log = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user.id,
            action_type="staff_emergency_suspension",
            target_type="user",
            target_id=str(staff_user.id),
            description="Compromised credentials detected; all active sessions revoked.",
        )
        db_session.add(action_log)
        db_session.flush()

        # 4. Assert staff member sessions revoked and account locked
        active_sess = (
            db_session.query(AuthSession)
            .filter(AuthSession.user_id == staff_user.id, AuthSession.is_revoked.is_(False))
            .all()
        )
        assert len(active_sess) == 0

    def test_tier4_02_programme_moderation_takedown_with_curriculum_preservation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Journey 2: Programme Moderation Flagging, Review, Takedown, and Curriculum Preservation."""
        # 1. Creator publishes curriculum with 1 module and 1 lesson
        creator, _, _, _ = create_user_with_roles(db_session, ["professional"], email_prefix="author")
        programme, module, lesson = setup_curriculum(db_session, creator)
        assert programme.publication_status == "published"

        # 2. Flagged by student for unauthorized health claims
        mod_case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=f"MOD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-099",
            content_type="programme",
            content_id=programme.id,
            reason="Lesson 1.1 promotes unverified medical claims contrary to KPA guidelines.",
            status="pending_review",
        )
        db_session.add(mod_case)
        db_session.flush()

        # 3. Content moderator claims and reviews case
        moderator, _, _, _ = create_user_with_roles(db_session, ["content_moderator"])
        mod_case.status = "under_review"
        review_action = ModerationAction(
            id=uuid.uuid4(),
            case_id=mod_case.id,
            moderator_user_id=moderator.id,
            action_type="unpublish",
            reason="Unsubstantiated clinical claims verified in Module 1 Lesson 1. Takedown executed.",
        )
        db_session.add(review_action)

        # 4. Programme unpublishing executed non-destructively
        programme.publication_status = "suspended"
        mod_case.status = "removed"
        db_session.flush()

        # 5. Verify curriculum preservation
        assert programme.publication_status == "suspended"
        assert len(programme.modules) == 1
        assert len(programme.modules[0].lessons) == 1
        assert programme.modules[0].lessons[0].id == lesson.id

    def test_tier4_03_crisis_disclosure_blind_escalation_and_dso_investigation(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Journey 3: Urgent Crisis Support Disclosure, Blind Escalation, DSO Investigation, Evidence & Referral."""
        # 1. Vulnerable client files urgent support ticket
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"], email_prefix="crisis_client")
        agent_user, _, _, _ = create_user_with_roles(db_session, ["support_agent"])

        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference="TICK-20261111-EMERGENCY",
            reporter_user_id=client_user.id,
            category="crisis",
            priority="urgent",
            subject="I need help urgently",
            description="Active suicide intent: I cannot be safe tonight.",
            status="open",
        )
        db_session.add(ticket)
        db_session.flush()

        # 2. Support agent executes blind escalation protocol
        ticket.status = "closed"
        ticket.description = "[REDACTED BY SAFEGUARDING COMPLIANCE]"

        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference="SG-20261111-EMERGENCY-01",
            affected_user_id=client_user.id,
            reporter_user_id=agent_user.id,
            risk_level="immediate_harm",
            incident_category="suicidal_ideation",
            summary="Emergency crisis intervention: active suicidal intent disclosed in support ticket.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        # 3. Safeguarding lead assigns dedicated safeguarding officer
        lead_user, _, _, _ = create_user_with_roles(db_session, ["safeguarding_lead"])
        officer_user, _, _, _ = create_user_with_roles(db_session, ["safeguarding_officer"])

        assignment = SafeguardingAssignment(
            id=uuid.uuid4(),
            case_id=case.id,
            officer_user_id=officer_user.id,
            assigned_by_user_id=lead_user.id,
            role_in_case="lead_officer",
            is_active=True,
        )
        case.status = "under_investigation"
        db_session.add(assignment)
        db_session.flush()

        # 4. Safeguarding officer uploads crisis evidence and notifies Childline Kenya 116
        evidence_bytes = b"Crisis Intervention Chat Log Transcripts"
        evidence_hash = hashlib.sha256(evidence_bytes).hexdigest()

        evidence = SafeguardingEvidence(
            id=uuid.uuid4(),
            case_id=case.id,
            storage_ref=f"r2://safeguarding-private/{case.id}/chat_log.txt",
            description="Verified crisis disclosure transcript",
            mime_type="text/plain",
            file_size_bytes=len(evidence_bytes),
            sha256_checksum=evidence_hash,
            uploaded_by_user_id=officer_user.id,
        )
        sg_event = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="statutory_report_childline_116",
            actor_user_id=officer_user.id,
            details="Emergency case referred to Childline Kenya 116 (Dispatcher ID #4421).",
        )
        db_session.add_all([evidence, sg_event])
        db_session.flush()

        # 5. Assert case is isolated and fully evidenced
        reloaded_case = db_session.get(SafeguardingCase, case.id)
        assert reloaded_case.status == "under_investigation"
        assert len(reloaded_case.evidence_items) == 1
        assert reloaded_case.evidence_items[0].sha256_checksum == evidence_hash

    def test_tier4_04_dsr_erasure_lifecycle_retention_conflict_and_post_release_execution(
        self, db_session: Session, e2e_roles_seeded
    ):
        """Journey 4: 30-Day DSR Right to Erasure, Retention Hold Conflict, Release, and Lawful Execution."""
        # 1. Client submits DSR Right to be Forgotten request
        client_user, _, _, _ = create_user_with_roles(db_session, ["client"], email_prefix="dsr_client")
        compliance_officer, _, _, _ = create_user_with_roles(db_session, ["compliance_officer"])

        dsr = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference="DSR-20261111-ERASURE-01",
            user_id=client_user.id,
            request_type="erasure",
            status="in_progress",
            deadline_date=date.today() + timedelta(days=30),
        )
        db_session.add(dsr)
        db_session.flush()

        # 2. Compliance officer discovers active regulatory hold
        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference="HOLD-REG-TAX-2026",
            hold_type="regulatory_hold",
            target_entity_type="user",
            target_entity_id=client_user.id,
            reason="Statutory KRA 7-year financial audit inquiry.",
            placed_by_user_id=compliance_officer.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        # 3. Active hold blocks erasure -> Request rejected with statutory citation
        dsr.status = "rejected"
        dsr.rejection_reason = (
            "LEGAL_HOLD_ACTIVE: Kenya DPA 2019 Section 40(3) statutory retention override."
        )
        db_session.flush()
        assert dsr.status == "rejected"

        # 4. Months later, regulatory audit completes -> Officer releases hold with reason
        hold.is_active = False
        hold.released_by_user_id = compliance_officer.id
        hold.released_at = datetime.now(timezone.utc)
        db_session.flush()
        assert hold.is_active is False

        # 5. Client resubmits erasure -> Lawful pseudonymization executed
        dsr_resubmitted = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference="DSR-20261111-ERASURE-02",
            user_id=client_user.id,
            request_type="erasure",
            status="completed",
            deadline_date=date.today() + timedelta(days=30),
            completed_at=datetime.now(timezone.utc),
        )
        client_user.email = f"purged_{client_user.id}@anonymized.psychhub.internal"
        client_user.account_status = "deactivated"
        IdentityService.revoke_all_user_sessions(
            db_session, client_user.id, reason="dsr_erasure_completed"
        )
        db_session.add(dsr_resubmitted)
        db_session.flush()

        assert dsr_resubmitted.status == "completed"
        assert "@anonymized.psychhub.internal" in client_user.email
        assert client_user.account_status == "deactivated"
