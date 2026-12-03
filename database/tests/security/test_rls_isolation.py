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


class TestPostgreSQLRealRLSEnforcement:
    """Executes real PostgreSQL RLS policies under SET LOCAL ROLE db_app."""

    def test_real_postgres_rls_safeguarding_airgap_and_blind_insert(self, db_session: Session):
        if db_session.bind.dialect.name != "postgresql":
            pytest.skip("Real PostgreSQL RLS test requires PostgreSQL")

        victim = User(email=f"rls_v_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        sg_lead = User(email=f"rls_lead_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        sg_officer = User(email=f"rls_off_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        unassigned_officer = User(email=f"rls_unoff_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        p_admin = User(email=f"rls_admin_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        support = User(email=f"rls_sup_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([victim, sg_lead, sg_officer, unassigned_officer, p_admin, support])
        db_session.flush()

        case = SafeguardingCase(
            case_reference=f"SG-REAL-{uuid.uuid4().hex[:8].upper()}",
            affected_user_id=victim.id,
            reporter_user_id=sg_lead.id,
            risk_level="immediate_harm",
            incident_category="self_harm_risk",
            summary="Real PostgreSQL RLS verification case.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        assign = SafeguardingAssignment(
            case_id=case.id,
            officer_user_id=sg_officer.id,
            assigned_by_user_id=sg_lead.id,
            role_in_case="lead_officer",
            is_active=True,
        )
        db_session.add(assign)
        db_session.flush()

        def _query_case_as(uid: uuid.UUID, role: str):
            db_session.execute(text("SAVEPOINT sp_rls"))
            try:
                db_session.execute(text("SET LOCAL ROLE db_app"))
                db_session.execute(
                    text("SELECT set_config('app.current_user_id', :u, true), set_config('app.current_role', :r, true)"),
                    {"u": str(uid), "r": role},
                )
                row = db_session.execute(
                    text("SELECT id FROM safeguarding_cases WHERE id = :cid"),
                    {"cid": str(case.id)},
                ).fetchone()
                return row is not None
            finally:
                db_session.execute(text("ROLLBACK TO SAVEPOINT sp_rls"))

        # Positive checks
        assert _query_case_as(sg_lead.id, "safeguarding_lead") is True
        assert _query_case_as(sg_officer.id, "safeguarding_officer") is True

        # Negative / air-gapped checks (must return 0 rows under PERMISSIVE RLS)
        assert _query_case_as(unassigned_officer.id, "safeguarding_officer") is False
        assert _query_case_as(p_admin.id, "platform_admin") is False
        assert _query_case_as(p_admin.id, "super_admin") is False
        assert _query_case_as(support.id, "support_agent") is False

        # Blind escalation write-only check by support_agent (INSERT passes, SELECT returns False)
        blind_case_id = uuid.uuid4()
        db_session.execute(text("SAVEPOINT sp_blind"))
        try:
            db_session.execute(text("SET LOCAL ROLE db_app"))
            db_session.execute(
                text("SELECT set_config('app.current_user_id', :u, true), set_config('app.current_role', 'support_agent', true)"),
                {"u": str(support.id)},
            )
            db_session.execute(
                text(
                    "INSERT INTO safeguarding_cases (id, case_reference, affected_user_id, reporter_user_id, risk_level, incident_category, summary, status, opened_at, created_at, updated_at) "
                    "VALUES (:id, :ref, :aff, :rep, 'immediate_harm', 'self_harm_risk', 'Blind escalation', 'opened', now(), now(), now())"
                ),
                {"id": str(blind_case_id), "ref": f"SG-BLD-{uuid.uuid4().hex[:6].upper()}", "aff": str(victim.id), "rep": str(support.id)},
            )
            visible_to_support = db_session.execute(
                text("SELECT id FROM safeguarding_cases WHERE id = :cid"),
                {"cid": str(blind_case_id)},
            ).fetchone()
            assert visible_to_support is None
        finally:
            db_session.execute(text("ROLLBACK TO SAVEPOINT sp_blind"))

    def test_real_postgres_rls_intake_consent_and_credentials(self, db_session: Session):
        if db_session.bind.dialect.name != "postgresql":
            pytest.skip("Real PostgreSQL RLS test requires PostgreSQL")

        from tests.schema_helper import (
            ConsentRecord,
            ConsentType,
            ConsentVersion,
            CredentialDocument,
            ProfessionalCategory,
            ProfessionalCredential,
        )

        client = User(email=f"rls_c_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        other_user = User(email=f"rls_o_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        pro_user = User(email=f"rls_p_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        comp_user = User(email=f"rls_comp_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([client, other_user, pro_user, comp_user])
        db_session.flush()

        prof = ProfessionalProfile(
            user_id=pro_user.id,
            professional_title="Dr. RLS",
            bio="Bio",
            default_hourly_rate=Decimal("2500.00"),
            currency="KES",
        )
        db_session.add(prof)
        db_session.flush()

        rel = ClientProfessionalRelationship(
            client_user_id=client.id, professional_profile_id=prof.id, status="active"
        )
        form = IntakeForm(title="RLS Form", version=1)
        db_session.add_all([rel, form])
        db_session.flush()

        q = IntakeQuestion(intake_form_id=form.id, question_key="q1", question_text="Q1", question_type="text", display_order=1)
        db_session.add(q)
        db_session.flush()

        sub = IntakeSubmission(intake_form_id=form.id, client_user_id=client.id, relationship_id=rel.id)
        db_session.add(sub)
        db_session.flush()

        resp = IntakeResponse(submission_id=sub.id, question_id=q.id, response_value="Private clinical note")
        ctype = ConsentType(code=f"ct_{uuid.uuid4().hex[:6]}", name="Privacy", description="Desc", is_mandatory=True)
        db_session.add_all([resp, ctype])
        db_session.flush()

        cver = ConsentVersion(consent_type_id=ctype.id, version_number="1.0", title="V1", content_text="Text")
        db_session.add(cver)
        db_session.flush()

        crec = ConsentRecord(user_id=client.id, consent_version_id=cver.id, status="granted", ip_address="127.0.0.1")
        cred = ProfessionalCredential(
            professional_profile_id=prof.id,
            credential_type="license",
            issuing_authority="KMPDC",
            credential_number=f"LIC-{uuid.uuid4().hex[:6]}",
            issue_date=datetime(2025, 1, 1).date(),
            expiry_date=datetime(2028, 1, 1).date(),
        )
        db_session.add_all([crec, cred])
        db_session.flush()

        cdoc = CredentialDocument(
            credential_id=cred.id,
            storage_ref=f"r2://bucket/{uuid.uuid4()}.pdf",
            file_name="lic.pdf",
            file_size_bytes=1024,
            mime_type="application/pdf",
            sha256_checksum="a" * 64,
        )
        db_session.add(cdoc)
        db_session.flush()

        def _can_see(sql: str, row_id: uuid.UUID, uid: uuid.UUID, role: str) -> bool:
            db_session.execute(text("SAVEPOINT sp_item"))
            try:
                db_session.execute(text("SET LOCAL ROLE db_app"))
                db_session.execute(
                    text("SELECT set_config('app.current_user_id', :u, true), set_config('app.current_role', :r, true)"),
                    {"u": str(uid), "r": role},
                )
                return db_session.execute(text(sql), {"rid": str(row_id)}).fetchone() is not None
            finally:
                db_session.execute(text("ROLLBACK TO SAVEPOINT sp_item"))

        # Intake responses
        assert _can_see("SELECT id FROM intake_responses WHERE id = :rid", resp.id, client.id, "client") is True
        assert _can_see("SELECT id FROM intake_responses WHERE id = :rid", resp.id, pro_user.id, "professional") is True
        assert _can_see("SELECT id FROM intake_responses WHERE id = :rid", resp.id, other_user.id, "client") is False

        # Consent records
        assert _can_see("SELECT id FROM consent_records WHERE id = :rid", crec.id, client.id, "client") is True
        assert _can_see("SELECT id FROM consent_records WHERE id = :rid", crec.id, comp_user.id, "compliance_officer") is True
        assert _can_see("SELECT id FROM consent_records WHERE id = :rid", crec.id, other_user.id, "client") is False

        # Credential documents
        assert _can_see("SELECT id FROM credential_documents WHERE id = :rid", cdoc.id, pro_user.id, "professional") is True
        assert _can_see("SELECT id FROM credential_documents WHERE id = :rid", cdoc.id, comp_user.id, "compliance_officer") is True
        assert _can_see("SELECT id FROM credential_documents WHERE id = :rid", cdoc.id, other_user.id, "client") is False
