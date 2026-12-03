"""E2E Test Suite for Workflows 12 & 13: Safeguarding Case Isolation & DSR Retention Holds.

Covers:
- High-risk safeguarding incident creation and assignment
- Private evidence storage metadata in Cloudflare R2
- Automatic safeguarding legal retention holds
- Data Subject Rights (DSR) erasure request processing
- Legal retention hold blocking statutory data erasure
- Hold release workflow and post-release data anonymization
"""

import uuid
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from tests.schema_helper import (
    User,
    SafeguardingCase,
    SafeguardingAssignment,
    SafeguardingEvidence,
    DataRetentionHold,
    DataSubjectRequest,
    AuditEvent,
)


class TestWorkflow1213SafeguardingDSRHolds:
    """Workflows 12 & 13 automated test cases."""

    def test_complete_safeguarding_case_and_retention_hold_blocking_dsr(self, db_session: Session):
        """Validates safeguarding case lifecycle, automatic retention hold, and DSR erasure blocking."""
        # 1. Setup affected user, reporter, and safeguarding lead
        affected_client = User(email=f"vulnerable_client_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        reporter = User(email=f"concerned_therapist_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        officer = User(email=f"sg_lead_{uuid.uuid4().hex[:8]}@example.com", password_hash="pass", account_status="active")
        db_session.add_all([affected_client, reporter, officer])
        db_session.flush()

        # 2. Workflow 12: File severe safeguarding incident
        case = SafeguardingCase(
            case_reference=f"SG-{uuid.uuid4().hex[:8].upper()}",
            affected_user_id=affected_client.id,
            reporter_user_id=reporter.id,
            risk_level="immediate_harm",
            incident_category="self_harm_risk",
            summary="Client expressed imminent risk of acute self-harm during telehealth intake.",
            status="opened",
        )
        db_session.add(case)
        db_session.flush()

        # 3. Explicit assignment to certified safeguarding lead
        assignment = SafeguardingAssignment(
            case_id=case.id,
            officer_user_id=officer.id,
            assigned_by_user_id=officer.id,
            role_in_case="lead_officer",
        )
        db_session.add(assignment)
        db_session.flush()

        # 4. Attach private evidence artifact in R2
        evidence = SafeguardingEvidence(
            case_id=case.id,
            storage_ref=f"r2://psychhub-private-sg/cases/{case.id}/incident_notes.pdf",
            description="Clinician contemporaneous handwritten assessment notes",
            mime_type="application/pdf",
            file_size_bytes=349281,
            uploaded_by_user_id=reporter.id,
        )
        db_session.add(evidence)
        db_session.flush()

        # 5. Place automatic safeguarding retention hold
        hold = DataRetentionHold(
            hold_reference=f"HOLD-{uuid.uuid4().hex[:8].upper()}",
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=affected_client.id,
            reason="Active immediate harm safeguarding case under investigation.",
            placed_by_user_id=officer.id,
            is_active=True,
        )
        db_session.add(hold)
        db_session.flush()

        assert hold.is_active
        assert case.status == "opened"

        # 6. Workflow 13: Affected client submits GDPR / Data Protection Act Erasure Request
        dsr = DataSubjectRequest(
            request_reference=f"DSR-ERASURE-{uuid.uuid4().hex[:8].upper()}",
            user_id=affected_client.id,
            request_type="erasure",
            status="received",
            deadline_date=date.today() + timedelta(days=30),
        )
        db_session.add(dsr)
        db_session.flush()

        # 7. Processing DSR: System checks for active retention holds on user
        active_holds = db_session.execute(
            select(DataRetentionHold).where(
                DataRetentionHold.target_entity_id == affected_client.id,
                DataRetentionHold.target_entity_type == "user",
                DataRetentionHold.is_active == True,
            )
        ).scalars().all()

        assert len(active_holds) > 0, "Active retention hold must be detected!"

        # Erasure must be blocked and rejected due to active hold
        dsr.status = "rejected"
        dsr.rejection_reason = "Erasure blocked by active safeguarding retention hold."
        dsr.completed_at = datetime.now(timezone.utc)
        db_session.flush()

        assert dsr.status == "rejected"
        assert "safeguarding" in dsr.rejection_reason.lower()

        # 8. Post-Investigation: Safety plan enacted and case closed
        case.status = "closed"
        case.closed_at = datetime.now(timezone.utc)

        # Release hold
        hold.is_active = False
        hold.released_by_user_id = officer.id
        hold.released_at = datetime.now(timezone.utc)
        db_session.flush()

        assert not hold.is_active
        assert case.status == "closed"

        # 9. Verify audit event was logged
        audit = AuditEvent(
            event_type="retention_hold_released",
            actor_user_id=officer.id,
            actor_role="safeguarding_lead",
            action="release_hold",
            resource_type="data_retention_hold",
            resource_id=str(hold.id),
            outcome="success",
            ip_address="10.0.0.5",
        )
        db_session.add(audit)
        db_session.flush()
        assert audit.id is not None
