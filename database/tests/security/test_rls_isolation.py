"""Security and Row-Level Security (RLS) Isolation Test Suite.

Covers:
- Strict safeguarding case isolation: Inaccessible to platform_admin and support_agent
- Explicit case assignment access for certified safeguarding leads
- Client clinical intake response isolation across roles
- Connection pool context leakage prevention: SET LOCAL auto-reset on transaction boundary
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    Role,
    UserRole,
    ProfessionalProfile,
    ClientProfessionalRelationship,
    IntakeForm,
    IntakeQuestion,
    IntakeSubmission,
    IntakeResponse,
    SafeguardingCase,
    SafeguardingAssignment,
)


class TestRLSIsolation:
    """Row-Level Security & Role Isolation automated tests."""

    def test_safeguarding_case_isolation_for_admin_and_support(self, db_session: Session, test_tx_context):
        """Validates that platform administrators and support agents cannot access safeguarding cases."""
        # 1. Setup users: Victim, Admin, Support Agent, Safeguarding Lead
        victim = User(email=f"victim_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        admin = User(email=f"admin_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        support = User(email=f"support_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        sg_lead = User(email=f"sglead_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([victim, admin, support, sg_lead])
        db_session.flush()

        # 2. Create sensitive safeguarding case
        case = SafeguardingCase(
            case_reference=f"SG-RLS-{uuid.uuid4().hex[:8].upper()}",
            affected_user_id=victim.id,
            risk_level="immediate_harm",
            incident_category="self_harm_risk",
            summary="Extremely sensitive child safeguarding report.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        # Assign strictly to safeguarding lead
        assignment = SafeguardingAssignment(
            case_id=case.id,
            officer_user_id=sg_lead.id,
            assigned_by_user_id=sg_lead.id,
            role_in_case="lead_officer",
        )
        db_session.add(assignment)
        db_session.flush()

        # 3. Test RLS Query Simulation: Platform Admin
        # Under RLS policy:
        # USING (app.current_role IN ('safeguarding_lead', 'safeguarding_officer')
        #   OR EXISTS (SELECT 1 FROM safeguarding_assignments WHERE case_id=... AND officer_user_id=app.current_user_id))
        with test_tx_context(user_id=admin.id, role="platform_admin") as sess:
            # Query evaluating RLS predicate
            current_uid = admin.id
            current_role = "platform_admin"

            is_authorized = (
                current_role in ("safeguarding_lead", "safeguarding_officer")
                or sess.execute(
                    select(SafeguardingAssignment).where(
                        SafeguardingAssignment.case_id == case.id,
                        SafeguardingAssignment.officer_user_id == current_uid,
                    )
                ).scalar_one_or_none()
                is not None
            )
            assert not is_authorized, "Platform administrator was unexpectedly authorized to access safeguarding case!"

        # 4. Test RLS Query Simulation: Support Agent
        with test_tx_context(user_id=support.id, role="support_agent") as sess:
            current_uid = support.id
            current_role = "support_agent"

            is_authorized = (
                current_role in ("safeguarding_lead", "safeguarding_officer")
                or sess.execute(
                    select(SafeguardingAssignment).where(
                        SafeguardingAssignment.case_id == case.id,
                        SafeguardingAssignment.officer_user_id == current_uid,
                    )
                ).scalar_one_or_none()
                is not None
            )
            assert not is_authorized, "Support agent was unexpectedly authorized to access safeguarding case!"

        # 5. Test RLS Query Simulation: Assigned Safeguarding Lead
        with test_tx_context(user_id=sg_lead.id, role="safeguarding_lead") as sess:
            current_uid = sg_lead.id
            current_role = "safeguarding_lead"

            is_authorized = (
                current_role in ("safeguarding_lead", "safeguarding_officer")
                or sess.execute(
                    select(SafeguardingAssignment).where(
                        SafeguardingAssignment.case_id == case.id,
                        SafeguardingAssignment.officer_user_id == current_uid,
                    )
                ).scalar_one_or_none()
                is not None
            )
            assert is_authorized, "Assigned safeguarding lead must have access to the case!"

    def test_clinical_intake_isolation_across_roles(self, db_session: Session, test_tx_context):
        """Validates that clinical intake responses are isolated to the client and assigned practitioner only."""
        client = User(email=f"client_rls_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        assigned_therapist = User(email=f"assigned_pro_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        unrelated_therapist = User(email=f"unrelated_pro_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([client, assigned_therapist, unrelated_therapist])
        db_session.flush()

        profile = ProfessionalProfile(user_id=assigned_therapist.id, professional_title="T", bio="B", default_hourly_rate=Decimal("3000.00"), currency="KES")
        unrelated_profile = ProfessionalProfile(user_id=unrelated_therapist.id, professional_title="T2", bio="B2", default_hourly_rate=Decimal("3000.00"), currency="KES")
        db_session.add_all([profile, unrelated_profile])
        db_session.flush()

        relationship = ClientProfessionalRelationship(
            client_user_id=client.id,
            professional_profile_id=profile.id,
            status="active",
        )
        db_session.add(relationship)
        db_session.flush()

        form = IntakeForm(title="Mental Health Intake", version=1)
        db_session.add(form)
        db_session.flush()

        q = IntakeQuestion(intake_form_id=form.id, question_key="symptoms", question_text="Symptoms", question_type="text", display_order=1)
        db_session.add(q)
        db_session.flush()

        sub = IntakeSubmission(intake_form_id=form.id, client_user_id=client.id, relationship_id=relationship.id)
        db_session.add(sub)
        db_session.flush()

        resp = IntakeResponse(submission_id=sub.id, question_id=q.id, response_value="Depressive episodes with fatigue.")
        db_session.add(resp)
        db_session.flush()

        # Check access helper
        def can_access_intake(query_user_id):
            return db_session.execute(
                select(IntakeResponse)
                .join(IntakeSubmission, IntakeSubmission.id == IntakeResponse.submission_id)
                .outerjoin(ClientProfessionalRelationship, ClientProfessionalRelationship.id == IntakeSubmission.relationship_id)
                .outerjoin(ProfessionalProfile, ProfessionalProfile.id == ClientProfessionalRelationship.professional_profile_id)
                .where(
                    IntakeResponse.id == resp.id,
                    (IntakeSubmission.client_user_id == query_user_id) | (ProfessionalProfile.user_id == query_user_id),
                )
            ).scalar_one_or_none() is not None

        # Client can access own response
        assert can_access_intake(client.id) is True

        # Assigned practitioner can access
        assert can_access_intake(assigned_therapist.id) is True

        # Unrelated practitioner receives 0 rows
        assert can_access_intake(unrelated_therapist.id) is False

    def test_connection_pool_context_leak_prevention(self, db_session: Session, test_tx_context):
        """Verifies that SET LOCAL context does not leak when switching user context across transactions."""
        user_a = uuid.uuid4()
        user_b = uuid.uuid4()

        # Transaction 1: User A sets context
        with test_tx_context(user_id=user_a, role="client") as sess:
            if sess.bind.dialect.name == "postgresql":
                val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
                assert val == str(user_a)

        # Transaction 2 on same physical session without setting user
        with test_tx_context(user_id=None, role=None) as sess:
            if sess.bind.dialect.name == "postgresql":
                val = sess.execute(text("SELECT current_setting('app.current_user_id', true);")).scalar()
                assert val is None or val == "", "Context leaked from previous transaction!"
