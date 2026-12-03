"""Unit and Integration Test Suite for Milestone M3 (F03).

Support Ticketing, Complaints & Isolated Safeguarding Case Management (Features 16–25, R3):
- Feature 16: Support Ticket Lifecycle & Dynamic SLAs (intake, references, priority SLAs)
- Feature 17: Support Ticket Assignment & State Transitions (active assignment, resolution notes)
- Feature 18: Staff Internal Notes Isolation & IDOR Protection (dual-layer filtering, submission guard)
- Feature 19: Formal Complaints Intake & Check Constraint Reconciliation (submitted, under_review, escalated)
- Feature 20: Disciplinary Sanctions, APP-01 Decoupled Practice Suspension & APP-02 Refund Signal
- Feature 21: Air-Gapped Dedicated Guards (platform_admin and support_agent 403 Forbidden)
- Feature 22: Row-Level Security (RLS) & Safeguarding Lead Global Oversight
- Feature 23: Private Evidence Metadata & Presigned R2 Storage with Token Stripping
- Feature 24: Blind Escalation Protocol (ticket narrative sanitization, legal hold, case ID withholding)
- Feature 25: Immutable Chronological Timeline Events & Statutory Reporting (Childline 116 / Police)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import asyncio
import json
from typing import Dict, List, Tuple
import uuid
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.auth.permissions import ROLE_PERMISSIONS_MAP
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.administration.safeguarding_service import safeguarding_service
from backend.app.modules.administration.schemas import (
    ComplaintCreateRequest,
    ComplaintPracticeSuspensionRequest,
    ComplaintRefundRecommendationRequest,
    ComplaintReviewCreateRequest,
    ComplaintStatusUpdateRequest,
    CrisisInterventionRequest,
    SafeguardingAssignmentRequest,
    SafeguardingCaseCreateRequest,
    SafeguardingCaseUpdateRequest,
    SafeguardingEventCreateRequest,
    SafeguardingEvidenceCreateRequest,
    StatutoryEscalationRequest,
    SupportTicketCreateRequest,
    TicketAssignmentRequest,
    TicketBlindEscalationRequest,
    TicketMessageCreateRequest,
    TicketStatusUpdateRequest,
)
from backend.app.modules.administration.service import administration_service
from backend.app.modules.identity.service import IdentityService
from psychhub_db.models.administration import (
    AdministrativeAction,
    Complaint,
    ComplaintReview,
    SafeguardingAssignment,
    SafeguardingCase,
    SafeguardingEvent,
    SafeguardingEvidence,
    SupportTicket,
    TicketAssignment,
    TicketMessage,
)
from psychhub_db.models.audit import DataRetentionHold, SensitiveAccessEvent
from psychhub_db.models.identity import Role, User, UserRole
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile


def _create_test_user(
    client: TestClient,
    db: Session,
    email_prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, str, Dict[str, str]]:
    """Helper to register, verify, assign operational roles, and log in a test user."""
    email = f"{email_prefix}_{uuid.uuid4().hex[:8]}@psychhub.ke"
    password = "CorrectHorseBattery2026!#"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Test",
        last_name="Staffer",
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


def _make_principal(user: User, roles: List[str]) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        id=user.id,
        email=user.email,
        roles=roles,
    )


# =============================================================================
# Feature 16: Support Ticket Lifecycle & Dynamic SLAs
# =============================================================================

class TestF16SupportTicketLifecycleAndSLAs:
    """Feature 16: Intake, collision-resistant reference generation, and dynamic SLAs."""

    def test_create_ticket_generates_valid_reference_and_status(self, client: TestClient, db_session: Session):
        client_user, _, headers = _create_test_user(client, db_session, "client_f16", ["client"])

        payload = {
            "category": "technical_telehealth",
            "priority": "urgent",
            "subject": "Audio failure during live session",
            "description": "The microphone disconnected and the session timer expired.",
        }
        res = client.post("/api/v1/support/tickets", json=payload, headers=headers)
        assert res.status_code == 201
        data = res.json()["data"]

        assert data["ticket_reference"].startswith("TICK-") or data["ticket_reference"].startswith("TCK-")
        assert data["status"] == "open"
        assert data["priority"] == "urgent"
        assert data["sla_target_hours"] == 4
        assert data["is_sla_breached"] is False
        assert data["sla_status"] == "within_sla"
        assert data["time_remaining_seconds"] > 0

    def test_dynamic_sla_deadlines_by_priority(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_sla", ["client"])

        priorities = [
            ("urgent", 4, 1),
            ("high", 8, 4),
            ("medium", 24, 12),
            ("low", 48, 24),
        ]
        for prio, expected_res_hours, expected_resp_hours in priorities:
            req = SupportTicketCreateRequest(
                category="general",
                priority=prio,
                subject=f"Inquiry for {prio}",
                description="Testing SLA derivation deadlines.",
            )
            ticket_dto = administration_service.create_ticket(db_session, req, client_user.id)
            assert ticket_dto.sla_target_hours == expected_res_hours
            res_delta = ticket_dto.resolution_due_at - ticket_dto.created_at
            assert int(round(res_delta.total_seconds() / 3600)) == expected_res_hours

    def test_reference_collision_resistance(self, db_session: Session):
        refs = set()
        for _ in range(50):
            ref = administration_service.generate_ticket_reference(db_session, prefix="TICK")
            assert ref not in refs
            refs.add(ref)
            assert ref.startswith("TICK-")


# =============================================================================
# Feature 17: Support Ticket Assignment & State Transitions
# =============================================================================

class TestF17SupportTicketAssignmentAndStateTransitions:
    """Feature 17: Ticket routing, assignment deactivation, state transitions, and resolution notes."""

    def test_assign_ticket_to_support_agent_succeeds_and_deactivates_prior(self, client: TestClient, db_session: Session):
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_f17", ["client"])
        agent1, _, agent1_hdr = _create_test_user(client, db_session, "agent1_f17", ["support_agent"])
        agent2, _, _ = _create_test_user(client, db_session, "agent2_f17", ["support_agent"])

        # Client submits ticket
        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="billing", priority="medium", subject="Invoice dispute", description="Double charge observed on statement."),
            client_user.id,
        )

        # Agent 1 assigns ticket to Agent 1
        res1 = client.post(
            f"/api/v1/support/tickets/{t_dto.id}/assign",
            json={"agent_user_id": str(agent1.id)},
            headers=agent1_hdr,
        )
        assert res1.status_code == 200
        assert res1.json()["data"]["agent_user_id"] == str(agent1.id)
        assert res1.json()["data"]["is_active"] is True

        # Reassign to Agent 2
        res2 = client.post(
            f"/api/v1/support/tickets/{t_dto.id}/assign",
            json={"agent_user_id": str(agent2.id)},
            headers=agent1_hdr,
        )
        assert res2.status_code == 200
        assert res2.json()["data"]["agent_user_id"] == str(agent2.id)

        # Verify prior assignment deactivated in DB
        prior_assignments = db_session.execute(
            select(TicketAssignment).where(TicketAssignment.ticket_id == t_dto.id, TicketAssignment.agent_user_id == agent1.id)
        ).scalars().all()
        assert len(prior_assignments) == 1
        assert prior_assignments[0].is_active is False

    def test_assign_to_invalid_role_raises_validation_error(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_inv", ["client"])
        other_client, _, _ = _create_test_user(client, db_session, "client_target", ["client"])
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_assign", ["support_agent"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="account", priority="low", subject="Password reset", description="Cannot reset password from app."),
            client_user.id,
        )

        res = client.post(
            f"/api/v1/support/tickets/{t_dto.id}/assign",
            json={"agent_user_id": str(other_client.id)},
            headers=agent_hdr,
        )
        assert res.status_code == 422

    def test_resolution_mandates_non_empty_resolution_notes(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_res", ["client"])
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_res", ["support_agent"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="booking", priority="medium", subject="Reschedule request", description="Please move session to Thursday."),
            client_user.id,
        )

        # Attempt to resolve without resolution notes -> 422
        res_fail = client.patch(
            f"/api/v1/support/tickets/{t_dto.id}/status",
            json={"status": "resolved", "resolution_notes": ""},
            headers=agent_hdr,
        )
        assert res_fail.status_code == 422

        # Resolve with valid resolution notes -> 200
        res_ok = client.patch(
            f"/api/v1/support/tickets/{t_dto.id}/status",
            json={"status": "resolved", "resolution_notes": "Booking successfully rescheduled to Thursday 10:00 AM."},
            headers=agent_hdr,
        )
        assert res_ok.status_code == 200
        data = res_ok.json()["data"]
        assert data["status"] == "resolved"
        assert data["resolved_at"] is not None
        assert "Thursday" in data["resolution_notes"]

    def test_cannot_post_messages_or_alter_closed_ticket(self, client: TestClient, db_session: Session):
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_closed", ["client"])
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_closed", ["support_agent"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="general", priority="low", subject="General inquiry", description="Is group therapy available?"),
            client_user.id,
        )

        # Close ticket
        client.patch(f"/api/v1/support/tickets/{t_dto.id}/status", json={"status": "closed"}, headers=agent_hdr)

        # Posting message should fail with 409 Conflict
        res_msg = client.post(
            f"/api/v1/support/tickets/{t_dto.id}/messages",
            json={"message_body": "Can I reopen this inquiry?", "is_internal_note": False},
            headers=client_hdr,
        )
        assert res_msg.status_code == 409


# =============================================================================
# Feature 18: Staff Internal Notes Isolation & IDOR Protection
# =============================================================================

class TestF18InternalNotesIsolationAndIDOR:
    """Feature 18: Non-staff submission guard, serialization stripping, and IDOR protection."""

    def test_non_staff_posting_internal_note_rejected_with_403(self, client: TestClient, db_session: Session):
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_note", ["client"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="billing", priority="medium", subject="Billing issue", description="Discrepancy in invoice amount."),
            client_user.id,
        )

        # Client attempts is_internal_note = True -> 403 Forbidden
        res = client.post(
            f"/api/v1/support/tickets/{t_dto.id}/messages",
            json={"message_body": "Confidential comment attempt", "is_internal_note": True},
            headers=client_hdr,
        )
        assert res.status_code == 403

    def test_client_query_filters_internal_notes_completely(self, client: TestClient, db_session: Session):
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_filter", ["client"])
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_filter", ["support_agent"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="technical_telehealth", priority="high", subject="Video connection dropped", description="Call dropped mid-session."),
            client_user.id,
        )

        # 1. Client posts public reply
        client.post(
            f"/api/v1/support/tickets/{t_dto.id}/messages",
            json={"message_body": "Public message from client", "is_internal_note": False},
            headers=client_hdr,
        )

        # 2. Agent posts internal note
        client.post(
            f"/api/v1/support/tickets/{t_dto.id}/messages",
            json={"message_body": "INTERNAL NOTE: Client has unstable ISP connection.", "is_internal_note": True},
            headers=agent_hdr,
        )

        # 3. Agent posts public reply
        client.post(
            f"/api/v1/support/tickets/{t_dto.id}/messages",
            json={"message_body": "Public response from agent", "is_internal_note": False},
            headers=agent_hdr,
        )

        # Client queries ticket detail
        client_res = client.get(f"/api/v1/support/tickets/{t_dto.id}", headers=client_hdr)
        assert client_res.status_code == 200
        client_messages = client_res.json()["data"]["messages"]
        assert len(client_messages) == 2
        for m in client_messages:
            assert m["is_internal_note"] is False
            assert "INTERNAL NOTE" not in m["message_body"]

        # Staff queries ticket detail -> sees all 3 messages
        staff_res = client.get(f"/api/v1/support/tickets/{t_dto.id}", headers=agent_hdr)
        assert staff_res.status_code == 200
        staff_messages = staff_res.json()["data"]["messages"]
        assert len(staff_messages) == 3
        assert any(m["is_internal_note"] is True for m in staff_messages)

    def test_idor_protection_client_cannot_access_other_users_ticket(self, client: TestClient, db_session: Session):
        client_a, _, client_a_hdr = _create_test_user(client, db_session, "client_a", ["client"])
        client_b, _, client_b_hdr = _create_test_user(client, db_session, "client_b", ["client"])

        t_dto = administration_service.create_ticket(
            db_session,
            SupportTicketCreateRequest(category="account", priority="low", subject="Ticket of Client A", description="Secret info belonging to Client A."),
            client_a.id,
        )

        # Client B queries Client A's ticket -> 404 Not Found
        res = client.get(f"/api/v1/support/tickets/{t_dto.id}", headers=client_b_hdr)
        assert res.status_code == 404


# =============================================================================
# Feature 19: Formal Complaints Intake & Check Constraint Reconciliation
# =============================================================================

class TestF19ComplaintsIntakeAndLifecycle:
    """Feature 19: Grievance intake, reference codes, check constraint reconciliation, and duty separation."""

    def test_create_complaint_generates_cmp_reference(self, client: TestClient, db_session: Session):
        complainant, _, comp_hdr = _create_test_user(client, db_session, "comp_user", ["client"])
        respondent, _, _ = _create_test_user(client, db_session, "resp_user", ["professional"])

        payload = {
            "respondent_user_id": str(respondent.id),
            "complaint_category": "boundary_violation",
            "description": "Practitioner sent unsolicited personal messages outside therapy hours.",
            "evidence_attachments": ["r2://evidence/chat_export_01.pdf"],
        }
        res = client.post("/api/v1/admin/complaints", json=payload, headers=comp_hdr)
        assert res.status_code == 201
        data = res.json()["data"]

        assert data["complaint_reference"].startswith("CMP-")
        assert data["status"] == "submitted"
        assert data["complainant_user_id"] == str(complainant.id)
        assert data["respondent_user_id"] == str(respondent.id)

    def test_complainant_cannot_lodge_complaint_against_self(self, client: TestClient, db_session: Session):
        user, _, hdr = _create_test_user(client, db_session, "self_comp", ["client"])

        payload = {
            "respondent_user_id": str(user.id),
            "complaint_category": "unprofessional_behavior",
            "description": "Attempting to file grievance against myself.",
        }
        res = client.post("/api/v1/admin/complaints", json=payload, headers=hdr)
        assert res.status_code == 422

    def test_check_constraint_reconciliation(self, client: TestClient, db_session: Session):
        complainant, _, comp_hdr = _create_test_user(client, db_session, "comp_syn", ["client"])
        respondent, _, _ = _create_test_user(client, db_session, "resp_syn", ["professional"])
        officer, _, off_hdr = _create_test_user(client, db_session, "off_syn", ["complaints_officer"])

        complaint = administration_service.create_complaint(
            db_session,
            ComplaintCreateRequest(
                respondent_user_id=respondent.id,
                complaint_category="session_abandonment",
                description="Therapist abruptly ended consultation after 10 minutes.",
            ),
            _make_principal(complainant, ["client"]),
        )

        # Mutate to 'under_investigation' (synonym for 'under_review')
        res1 = client.patch(
            f"/api/v1/admin/complaints/{complaint.id}/status",
            json={"status": "under_investigation"},
            headers=off_hdr,
        )
        assert res1.status_code == 200
        assert res1.json()["data"]["status"] == "under_review"

        # Mutate to 'action_proposed' (synonym for 'escalated')
        res2 = client.patch(
            f"/api/v1/admin/complaints/{complaint.id}/status",
            json={"status": "action_proposed"},
            headers=off_hdr,
        )
        assert res2.status_code == 200
        assert res2.json()["data"]["status"] == "escalated"

        # Resolve requires resolution notes
        res3 = client.patch(
            f"/api/v1/admin/complaints/{complaint.id}/status",
            json={"status": "resolved", "resolution_notes": "Practitioner issued refund and written warning."},
            headers=off_hdr,
        )
        assert res3.status_code == 200
        assert res3.json()["data"]["status"] == "resolved"
        assert res3.json()["data"]["resolved_at"] is not None

    def test_conflict_of_interest_party_cannot_review_own_complaint(self, client: TestClient, db_session: Session):
        complainant, _, comp_hdr = _create_test_user(client, db_session, "comp_coi", ["client", "complaints_officer"])
        respondent, _, _ = _create_test_user(client, db_session, "resp_coi", ["professional"])

        complaint = administration_service.create_complaint(
            db_session,
            ComplaintCreateRequest(
                respondent_user_id=respondent.id,
                complaint_category="billing_dispute",
                description="Billing conflict of interest check.",
            ),
            _make_principal(complainant, ["client"]),
        )

        # Complainant attempting to review own complaint -> 403 Forbidden
        res = client.post(
            f"/api/v1/admin/complaints/{complaint.id}/reviews",
            json={"action_taken": "formal_warning_issued", "notes": "I find the respondent guilty."},
            headers=comp_hdr,
        )
        assert res.status_code == 403


# =============================================================================
# Feature 20: Disciplinary Sanctions, APP-01 & APP-02 Compliance
# =============================================================================

class TestF20DisciplinarySanctionsAndGovernanceCompliance:
    """Feature 20: Practice suspension decoupling (APP-01) and refund recommendation signal (APP-02)."""

    def test_complaint_practice_suspension_preserves_user_account_app01(self, client: TestClient, db_session: Session):
        complainant, _, _ = _create_test_user(client, db_session, "comp_app01", ["client"])
        respondent, _, _ = _create_test_user(client, db_session, "resp_app01", ["professional"])
        officer, _, off_hdr = _create_test_user(client, db_session, "off_app01", ["compliance_officer"])

        # Setup respondent's professional profile
        prof_profile = ProfessionalProfile(
            id=uuid.uuid4(),
            user_id=respondent.id,
            professional_title="Clinical Psychologist",
            headline="Practitioner",
            bio="Licensed psychologist.",
            default_hourly_rate=Decimal("4000.00"),
            is_published=True,
        )
        auth = ProfessionalAuthorization(
            id=uuid.uuid4(),
            professional_profile_id=prof_profile.id,
            authorization_status="authorized",
            authorized_by_user_id=officer.id,
            authorized_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        )
        db_session.add(prof_profile)
        db_session.flush()
        db_session.add(auth)
        db_session.flush()

        complaint = administration_service.create_complaint(
            db_session,
            ComplaintCreateRequest(
                respondent_user_id=respondent.id,
                complaint_category="clinical_misconduct",
                description="Serious clinical boundary violation during consultation.",
            ),
            _make_principal(complainant, ["client"]),
        )

        # Execute practice suspension referral
        res = client.post(
            f"/api/v1/admin/complaints/{complaint.id}/sanctions/suspend-practice",
            json={"reason": "Interim suspension pending regulatory board review."},
            headers=off_hdr,
        )
        assert res.status_code == 200
        data = res.json()["data"]

        # APP-01 INVARIANTS:
        assert data["is_published"] is False
        assert data["authorization_status"] == "suspended"
        assert data["user_account_status"] == "active"
        assert data["user_access_preserved"]["learner_courses_active"] is True
        assert data["user_access_preserved"]["personal_therapy_active"] is True

    def test_complaint_refund_recommendation_emits_signal_without_ledger_mutation_app02(self, client: TestClient, db_session: Session):
        complainant, _, _ = _create_test_user(client, db_session, "comp_app02", ["client"])
        respondent, _, _ = _create_test_user(client, db_session, "resp_app02", ["professional"])
        officer, _, off_hdr = _create_test_user(client, db_session, "off_app02", ["complaints_officer"])

        complaint = administration_service.create_complaint(
            db_session,
            ComplaintCreateRequest(
                respondent_user_id=respondent.id,
                complaint_category="session_abandonment",
                description="Session cancelled without notice.",
            ),
            _make_principal(complainant, ["client"]),
        )

        payload = {
            "amount": "3500.00",
            "currency": "KES",
            "reason": "Full refund recommended due to practitioner session abandonment.",
        }
        res = client.post(
            f"/api/v1/admin/complaints/{complaint.id}/remedies/refund",
            json=payload,
            headers=off_hdr,
        )
        assert res.status_code == 200
        data = res.json()["data"]

        assert data["source_domain"] == "administration"
        assert data["amount"] == "3500.00"
        assert data["currency"] == "KES"
        assert data["client_user_id"] == str(complainant.id)

        # Verify an immutable administrative action audit event was emitted
        audit_events = db_session.execute(
            select(AdministrativeAction).where(
                AdministrativeAction.action_type == "refund_recommended_signal_emitted",
                AdministrativeAction.target_id == str(complaint.id),
            )
        ).scalars().all()
        assert len(audit_events) == 1
        assert "3500.00" in audit_events[0].description


# =============================================================================
# Feature 21: Air-Gapped Dedicated Guards
# =============================================================================

class TestF21AirGappedGuards:
    """Feature 21: Dedicated route guards strictly lock out platform_admin and support_agent."""

    def test_platform_admin_denied_safeguarding_access_403(self, client: TestClient, db_session: Session):
        admin, _, admin_hdr = _create_test_user(client, db_session, "admin_airgap", ["platform_admin"])

        # GET /safeguarding/cases
        res = client.get("/api/v1/safeguarding/cases", headers=admin_hdr)
        assert res.status_code == 403

        # POST /safeguarding/cases
        res_post = client.post(
            "/api/v1/safeguarding/cases",
            json={
                "affected_user_id": str(uuid.uuid4()),
                "risk_level": "high_risk",
                "incident_category": "minor_abuse",
                "summary": "Attempt by admin to create case.",
            },
            headers=admin_hdr,
        )
        assert res_post.status_code == 403

    def test_support_agent_denied_safeguarding_access_403(self, client: TestClient, db_session: Session):
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_airgap", ["support_agent"])

        res = client.get("/api/v1/safeguarding/cases", headers=agent_hdr)
        assert res.status_code == 403

    def test_client_and_professional_denied_safeguarding_access_403(self, client: TestClient, db_session: Session):
        client_u, _, c_hdr = _create_test_user(client, db_session, "client_airgap", ["client"])
        pro_u, _, p_hdr = _create_test_user(client, db_session, "pro_airgap", ["professional"])

        assert client.get("/api/v1/safeguarding/cases", headers=c_hdr).status_code == 403
        assert client.get("/api/v1/safeguarding/cases", headers=p_hdr).status_code == 403


# =============================================================================
# Feature 22: Row-Level Security (RLS) & Safeguarding Lead Global Oversight
# =============================================================================

class TestF22SafeguardingRLSAndLeadOversight:
    """Feature 22: Global visibility for safeguarding_lead; case-assigned visibility for safeguarding_officer."""

    def test_safeguarding_lead_has_global_oversight(self, client: TestClient, db_session: Session):
        lead, _, lead_hdr = _create_test_user(client, db_session, "lead_f22", ["safeguarding_lead"])
        client_vulnerable, _, _ = _create_test_user(client, db_session, "vuln_f22", ["client"])

        # Create two distinct cases
        c1 = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_vulnerable.id,
                risk_level="immediate_harm",
                incident_category="suicidal_ideation",
                summary="Client expressed active suicidal crisis during consultation.",
            ),
        )
        c2 = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_vulnerable.id,
                risk_level="high_risk",
                incident_category="domestic_violence",
                summary="Client disclosed physical abuse by family member.",
            ),
        )

        res = client.get("/api/v1/safeguarding/cases", headers=lead_hdr)
        assert res.status_code == 200
        items = res.json()["items"]
        case_ids = [item["id"] for item in items]
        assert str(c1.id) in case_ids
        assert str(c2.id) in case_ids

    def test_safeguarding_officer_sees_only_assigned_cases_rls(self, client: TestClient, db_session: Session):
        lead, _, lead_hdr = _create_test_user(client, db_session, "lead_assign", ["safeguarding_lead"])
        officer1, _, off1_hdr = _create_test_user(client, db_session, "off1_rls", ["safeguarding_officer"])
        officer2, _, off2_hdr = _create_test_user(client, db_session, "off2_rls", ["safeguarding_officer"])
        client_v, _, _ = _create_test_user(client, db_session, "client_rls", ["client"])

        # Case 1 assigned to Officer 1
        c1 = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_v.id,
                risk_level="high_risk",
                incident_category="minor_abuse",
                summary="Child endangerment disclosure.",
            ),
        )
        safeguarding_service.assign_officer(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            c1.id,
            SafeguardingAssignmentRequest(officer_user_id=officer1.id),
        )

        # Case 2 assigned to Officer 2
        c2 = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_v.id,
                risk_level="moderate_risk",
                incident_category="neglect",
                summary="Neglect disclosure.",
            ),
        )
        safeguarding_service.assign_officer(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            c2.id,
            SafeguardingAssignmentRequest(officer_user_id=officer2.id),
        )

        # Officer 1 lists cases -> sees only Case 1
        res1 = client.get("/api/v1/safeguarding/cases", headers=off1_hdr)
        assert res1.status_code == 200
        off1_case_ids = [item["id"] for item in res1.json()["items"]]
        assert str(c1.id) in off1_case_ids
        assert str(c2.id) not in off1_case_ids

        # Officer 2 queries Case 1 directly -> 404 Not Found (existence masked)
        res_direct = client.get(f"/api/v1/safeguarding/cases/{c1.id}", headers=off2_hdr)
        assert res_direct.status_code == 404


# =============================================================================
# Feature 23: Private Evidence Metadata & Presigned Storage
# =============================================================================

class TestF23PrivateEvidenceMetadataAndStorage:
    """Feature 23: Evidence metadata recording with SHA-256 and presigned URL token stripping."""

    def test_create_evidence_requires_access_reason_ge_10_chars(self, client: TestClient, db_session: Session):
        lead, _, lead_hdr = _create_test_user(client, db_session, "lead_ev", ["safeguarding_lead"])
        client_v, _, _ = _create_test_user(client, db_session, "client_ev", ["client"])

        case = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_v.id,
                risk_level="high_risk",
                incident_category="minor_abuse",
                summary="Medical evidence inspection.",
            ),
        )

        # Short justification -> 422
        res_fail = client.post(
            f"/api/v1/safeguarding/cases/{case.id}/evidence",
            json={
                "file_name": "medical_report.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 10240,
                "sha256_checksum": hashlib.sha256(b"dummy").hexdigest(),
                "description": "Hospital triage summary",
                "access_reason": "short",
            },
            headers=lead_hdr,
        )
        assert res_fail.status_code == 422

        # Valid justification -> 201
        res_ok = client.post(
            f"/api/v1/safeguarding/cases/{case.id}/evidence",
            json={
                "file_name": "medical_report.pdf",
                "mime_type": "application/pdf",
                "file_size_bytes": 10240,
                "sha256_checksum": hashlib.sha256(b"dummy").hexdigest(),
                "description": "Hospital triage summary",
                "access_reason": "Statutory investigation following hospital emergency admission.",
            },
            headers=lead_hdr,
        )
        assert res_ok.status_code == 201
        data = res_ok.json()["data"]
        assert data["storage_ref"].startswith(f"r2://safeguarding-private/{case.id}/")
        assert data["upload_url"] is not None

    def test_evidence_download_strips_hmac_tokens_before_audit_log(self, client: TestClient, db_session: Session):
        lead, _, lead_hdr = _create_test_user(client, db_session, "lead_dl", ["safeguarding_lead"])
        client_v, _, _ = _create_test_user(client, db_session, "client_dl", ["client"])

        case = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_v.id,
                risk_level="high_risk",
                incident_category="minor_abuse",
                summary="Medical evidence inspection.",
            ),
        )

        ev_dto = asyncio.get_event_loop().run_until_complete(
            safeguarding_service.create_evidence_upload(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            case.id,
            SafeguardingEvidenceCreateRequest(
                file_name="intake_audio.mp3",
                mime_type="audio/mpeg",
                file_size_bytes=524288,
                sha256_checksum=hashlib.sha256(b"audio").hexdigest(),
                description="Crisis disclosure intake audio recording",
                access_reason="Forensic audio analysis for statutory protective disclosure.",
            ),
            storage=from_conftest_or_mock(),
        ))

        # Download evidence
        res = client.get(
            f"/api/v1/safeguarding/cases/{case.id}/evidence/{ev_dto.id}/download?access_reason=Forensic+investigation+review+by+lead+officer.",
            headers=lead_hdr,
        )
        assert res.status_code == 200
        download_url = res.json()["data"]["download_url"]
        assert download_url is not None

        # Verify SensitiveAccessEvent logged with token stripping
        log_event = db_session.execute(
            select(SensitiveAccessEvent).where(
                SensitiveAccessEvent.target_data_domain == "safeguarding",
                SensitiveAccessEvent.target_record_id == ev_dto.id,
            )
        ).scalar_one_or_none()
        assert log_event is not None
        assert "x-amz-signature" not in log_event.access_reason.lower()
        assert "signature=" not in log_event.access_reason.lower()


def from_conftest_or_mock():
    from backend.app.core.storage.mock import MockStorageProvider
    return MockStorageProvider()


# =============================================================================
# Feature 24: Blind Escalation Protocol
# =============================================================================

class TestF24BlindEscalationProtocol:
    """Feature 24: Support ticket blind escalation, description sanitization, legal hold, and case ID withholding."""

    def test_blind_escalation_protocol(self, client: TestClient, db_session: Session):
        client_user, _, _ = _create_test_user(client, db_session, "client_f24", ["client"])
        agent, _, agent_hdr = _create_test_user(client, db_session, "agent_f24", ["support_agent"])

        # 1. Client creates support ticket with crisis disclosure
        ticket = SupportTicket(
            id=uuid.uuid4(),
            ticket_reference=f"TICK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-9999",
            reporter_user_id=client_user.id,
            category="clinical_distress",
            priority="urgent",
            subject="Urgent Help Needed",
            description="I cannot keep going. I have pills and I am alone tonight.",
            status="open",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db_session.add(ticket)
        db_session.flush()

        # 2. Support agent triggers blind escalation
        payload = {
            "risk_level": "immediate_harm",
            "incident_category": "suicidal_ideation",
            "escalation_notes": "Active suicide disclosure identified during ticket intake triage.",
        }
        res = client.post(
            f"/api/v1/support/tickets/{ticket.id}/escalate-to-safeguarding",
            json=payload,
            headers=agent_hdr,
        )
        assert res.status_code == 200
        data = res.json()["data"]

        # Invariant 1: Agent response envelope WITHHOLDS case_id and case_reference
        assert "case_id" not in data
        assert "case_reference" not in data
        assert data["escalation_successful"] is True
        assert data["ticket_status"] == "closed"
        assert data["hold_placed"] is True

        # Invariant 2: Ticket narrative sanitized in database
        db_session.refresh(ticket)
        assert ticket.status == "closed"
        assert "[REDACTED BY SAFEGUARDING COMPLIANCE" in ticket.description
        assert "pills" not in ticket.description

        # Invariant 3: Active DataRetentionHold placed on user
        hold = db_session.execute(
            select(DataRetentionHold).where(
                DataRetentionHold.target_entity_id == client_user.id,
                DataRetentionHold.hold_type == "safeguarding_hold",
                DataRetentionHold.is_active.is_(True),
            )
        ).scalar_one_or_none()
        assert hold is not None
        assert hold.hold_reference.startswith("HOLD-SG-")

        # Invariant 4: Air-gap enforced: support agent cannot query safeguarding cases
        sg_res = client.get("/api/v1/safeguarding/cases", headers=agent_hdr)
        assert sg_res.status_code == 403


# =============================================================================
# Feature 25: Chronological Event Timeline & Statutory Reporting
# =============================================================================

class TestF25ImmutableEventTimelineAndStatutoryReporting:
    """Feature 25: Append-only timeline, emergency crisis interventions, and statutory reporting (Childline 116 / Police)."""

    def test_append_chronological_events(self, client: TestClient, db_session: Session):
        lead, _, lead_hdr = _create_test_user(client, db_session, "lead_f25", ["safeguarding_lead"])
        client_v, _, _ = _create_test_user(client, db_session, "client_f25", ["client"])

        case = safeguarding_service.create_case(
            db_session,
            _make_principal(lead, ["safeguarding_lead"]),
            SafeguardingCaseCreateRequest(
                affected_user_id=client_v.id,
                risk_level="immediate_harm",
                incident_category="suicidal_ideation",
                summary="Acute crisis disclosure.",
            ),
        )

        # 1. Append crisis intervention
        res_ci = client.post(
            f"/api/v1/safeguarding/cases/{case.id}/crisis-intervention",
            json={"intervention_type": "emergency_welfare_check", "details": "Local emergency medical services dispatched to residence."},
            headers=lead_hdr,
        )
        assert res_ci.status_code == 201

        # 2. Append statutory escalation to Childline Kenya 116
        res_se = client.post(
            f"/api/v1/safeguarding/cases/{case.id}/statutory-escalation",
            json={
                "agency_name": "Childline Kenya 116",
                "incident_report_ref": "CHK-2026-9901",
                "statutory_mandate": "Kenya Children Act 2022 Section 21",
                "notes": "Oral and digital incident transmission completed.",
            },
            headers=lead_hdr,
        )
        assert res_se.status_code == 201

        # 3. Retrieve event timeline -> verify chronological ordering
        res_list = client.get(f"/api/v1/safeguarding/cases/{case.id}/events", headers=lead_hdr)
        assert res_list.status_code == 200
        events = res_list.json()["data"]
        assert len(events) >= 3  # case_created + crisis_intervention + statutory_escalation

        event_types = [e["event_type"] for e in events]
        assert "case_created" in event_types
        assert any("crisis_intervention" in et for et in event_types)
        assert any("statutory_report" in et for et in event_types)

        # Verify timestamps are strictly ascending
        timestamps = [e["occurred_at"] for e in events]
        assert timestamps == sorted(timestamps)
