"""Unit and Integration Test Suite for Milestone M5 (F05 & F06).

Audit, Sensitive-Access Logging, Privacy, DSR & Retention Governance (Features 32–40, R5):
- Feature 32: Universal Audit Event Ingestion
- Feature 33: Cryptographic Audit Forward Integrity (Forward SHA-256 Hash Chaining)
- Feature 34: Synchronous Sensitive-Access Logging (>=10 char reason, domain constraints)
- Feature 35: Sensitive Access Token Stripping (HMAC tokens, query parameters)
- Feature 36: Privacy Notice Versioning & Consent (Kenya DPA 2019 statutory notices)
- Feature 37: 30-Day Statutory DSR Lifecycle (access, erasure, rectification, portability)
- Feature 38: Lawful Account Erasure & Pseudonymization (profile scrub, session revocation)
- Feature 39: Legal & Retention Hold Governance (legal_hold, safeguarding_hold, regulatory_hold)
- Feature 40: Absolute Retention Invariant (Active holds strictly override DSR erasure)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from typing import Dict, List, Tuple
import urllib.parse
import uuid
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.audit.logger import (
    log_audit_event,
    log_sensitive_access_event,
    strip_hmac_tokens,
)
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    SensitiveAccessDeniedError,
    ValidationError,
)
from backend.app.modules.administration.privacy_service import (
    GENESIS_HASH,
    privacy_service,
)
from backend.app.modules.administration.schemas import (
    DataRetentionHoldCreateRequest,
    DataRetentionHoldReleaseRequest,
    DataSubjectRequestCreateRequest,
    DataSubjectRequestStatusUpdateRequest,
    PrivacyNoticeCreateRequest,
)
from backend.app.modules.identity.service import IdentityService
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


# =============================================================================
# Test Setup Helpers
# =============================================================================

def _create_test_user(
    client: TestClient,
    db: Session,
    handle_prefix: str,
    roles: List[str],
    account_status: str = "active",
) -> Tuple[User, str, Dict[str, str]]:
    unique_suffix = uuid.uuid4().hex[:6]
    email = f"{handle_prefix}_{unique_suffix}@psychhub.internal"
    password = "CorrectHorseBattery99!!"

    user, _, token = IdentityService.register_user(
        db=db,
        email=email,
        password=password,
        first_name="Test",
        last_name="PrivacyUser",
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
# Feature 32 & 33: Universal Audit & Forward Hash Chaining
# =============================================================================

class TestF32F33AuditAndForwardHashChaining:
    """Features 32 & 33: Append-only audit logs with cryptographic SHA-256 hash chaining."""

    def test_record_chained_audit_event_creates_linked_chain(self, client: TestClient, db_session: Session):
        officer, _, _ = _create_test_user(client, db_session, "auditor_f33", ["compliance_officer"])

        ev1 = privacy_service.record_chained_audit_event(
            db=db_session,
            event_type="user.account.suspended",
            actor_user_id=officer.id,
            actor_role="compliance_officer",
            action="SUSPEND",
            resource_type="user",
            resource_id=str(uuid.uuid4()),
        )
        db_session.flush()

        meta1 = json.loads(ev1.metadata_json)
        assert "_integrity" in meta1
        assert meta1["_integrity"]["prev_hash"] == GENESIS_HASH
        hash1 = meta1["_integrity"]["current_hash"]
        assert len(hash1) == 64

        # Second event links to hash1
        ev2 = privacy_service.record_chained_audit_event(
            db=db_session,
            event_type="user.account.reactivated",
            actor_user_id=officer.id,
            actor_role="compliance_officer",
            action="REACTIVATE",
            resource_type="user",
            resource_id=str(uuid.uuid4()),
        )
        db_session.flush()

        meta2 = json.loads(ev2.metadata_json)
        assert meta2["_integrity"]["prev_hash"] == hash1
        hash2 = meta2["_integrity"]["current_hash"]
        assert hash2 != hash1

        # Verification endpoint verifies chain integrity
        verif = privacy_service.verify_audit_chain(db_session, limit=10)
        assert verif.verified is True
        assert verif.events_checked >= 2

    def test_tampered_audit_event_detected_by_chain_verification(self, client: TestClient, db_session: Session):
        officer, _, _ = _create_test_user(client, db_session, "auditor_tamper", ["compliance_officer"])

        ev = privacy_service.record_chained_audit_event(
            db=db_session,
            event_type="policy.updated",
            actor_user_id=officer.id,
            actor_role="compliance_officer",
            action="UPDATE",
            resource_type="policy",
            resource_id="PRIVACY_V1",
        )
        db_session.flush()

        # Tamper with the metadata
        meta = json.loads(ev.metadata_json)
        meta["_integrity"]["current_hash"] = "f" * 64
        ev.metadata_json = json.dumps(meta)
        db_session.flush()

        # Verification must detect the broken link
        verif = privacy_service.verify_audit_chain(db_session, limit=10)
        assert verif.verified is False
        assert verif.broken_link_id == ev.id


# =============================================================================
# Feature 34 & 35: Sensitive Access Logging & Token Stripping
# =============================================================================

class TestF34F35SensitiveAccessAndTokenStripping:
    """Features 34 & 35: Mandatory justification >=10 chars and HMAC parameter stripping."""

    def test_sensitive_access_reason_length_enforcement(self, client: TestClient, db_session: Session):
        officer, _, _ = _create_test_user(client, db_session, "officer_f34", ["safeguarding_officer"])
        rec_id = uuid.uuid4()

        # Short reason (< 10 chars) raises SensitiveAccessDeniedError
        with pytest.raises(SensitiveAccessDeniedError):
            log_sensitive_access_event(
                db=db_session,
                accessor_user_id=officer.id,
                accessor_role="safeguarding_officer",
                target_data_domain="safeguarding",
                target_record_id=rec_id,
                access_reason="too short",
            )

        # Valid reason (>= 10 chars) succeeds
        ev = log_sensitive_access_event(
            db=db_session,
            accessor_user_id=officer.id,
            accessor_role="safeguarding_officer",
            target_data_domain="safeguarding",
            target_record_id=rec_id,
            access_reason="Statutory safeguarding case inspection pursuant to Section 15.",
        )
        db_session.flush()
        assert ev.id is not None
        assert len(ev.access_reason) >= 10

    def test_sensitive_access_token_stripping(self):
        raw_url = "https://r2.psychhub.internal/safeguarding/case_123.pdf?X-Amz-Signature=secret_sig_9988&X-Amz-Algorithm=AWS4-HMAC-SHA256&expires=900"
        clean = strip_hmac_tokens(raw_url)

        assert "Signature" not in clean
        assert "secret_sig_9988" not in clean
        assert "expires=900" in clean


# =============================================================================
# Feature 36: Privacy Notice Versioning & Consent
# =============================================================================

class TestF36PrivacyNoticeVersioningAndConsent:
    """Feature 36: Publishing statutory privacy policy versions and recording user consent."""

    def test_create_and_acknowledge_privacy_notice(self, client: TestClient, db_session: Session):
        compliance, _, comp_hdr = _create_test_user(client, db_session, "comp_f36", ["compliance_officer"])
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_f36", ["client"])

        # 1. Publish notice
        notice_req = PrivacyNoticeCreateRequest(
            version_label="2026.1-DPA-COMPLIANT",
            content="Standard statutory privacy policy pursuant to Kenya Data Protection Act 2019.",
            is_active=True,
        )
        notice_dto = privacy_service.create_privacy_notice(
            db=db_session,
            principal=_make_principal(compliance, ["compliance_officer"]),
            request=notice_req,
        )
        assert notice_dto.version_label == "2026.1-DPA-COMPLIANT"

        # 2. Get active notice via API
        active_res = client.get("/api/v1/admin/privacy-notices/active", headers=client_hdr)
        assert active_res.status_code == 200
        assert active_res.json()["data"]["version_label"] == "2026.1-DPA-COMPLIANT"

        # 3. User acknowledges notice
        ack_res = client.post(
            f"/api/v1/admin/privacy-notices/{notice_dto.id}/acknowledge",
            headers=client_hdr,
        )
        assert ack_res.status_code == 200
        assert ack_res.json()["data"]["user_id"] == str(client_user.id)


# =============================================================================
# Feature 37: 30-Day Statutory DSR Lifecycle
# =============================================================================

class TestF37StatutoryDSRLifecycle:
    """Feature 37: 30-day statutory countdown, DSR status transitions, and timeline notes."""

    def test_dsr_creation_sets_thirty_day_statutory_deadline(self, client: TestClient, db_session: Session):
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_f37", ["client"])

        res = client.post(
            "/api/v1/admin/dsr",
            json={"request_type": "access", "details": "Full personal data export"},
            headers=client_hdr,
        )
        assert res.status_code == 201
        data = res.json()["data"]

        expected_deadline = (date.today() + timedelta(days=30)).isoformat()
        assert data["deadline_date"] == expected_deadline
        assert data["request_type"] == "access"
        assert data["status"] == "received"
        assert len(data["events"]) == 1

    def test_dsr_status_transitions_and_timeline_events(self, client: TestClient, db_session: Session):
        compliance, _, comp_hdr = _create_test_user(client, db_session, "comp_f37", ["compliance_officer"])
        client_user, _, _ = _create_test_user(client, db_session, "client_dsr_trans", ["client"])

        dsr_dto = privacy_service.create_dsr(
            db=db_session,
            principal=_make_principal(client_user, ["client"]),
            request=DataSubjectRequestCreateRequest(request_type="rectification"),
        )

        # Transition: received -> verifying_identity
        updated = privacy_service.update_dsr_status(
            db=db_session,
            principal=_make_principal(compliance, ["compliance_officer"]),
            request_id=dsr_dto.id,
            update_req=DataSubjectRequestStatusUpdateRequest(
                status="verifying_identity",
                notes="Government ID requested for verification.",
            ),
        )
        assert updated.status == "verifying_identity"
        assert len(updated.events) == 2

        # Transition: verifying_identity -> completed
        completed = privacy_service.update_dsr_status(
            db=db_session,
            principal=_make_principal(compliance, ["compliance_officer"]),
            request_id=dsr_dto.id,
            update_req=DataSubjectRequestStatusUpdateRequest(
                status="completed",
                notes="Rectification completed successfully.",
            ),
        )
        assert completed.status == "completed"
        assert completed.completed_at is not None


# =============================================================================
# Feature 39 & 40: Legal Retention Holds & Absolute Override Invariant
# =============================================================================

class TestF39F40RetentionHoldsAndAbsoluteOverride:
    """Features 39 & 40: Active holds strictly override and block DSR erasure."""

    def test_place_and_release_retention_hold(self, client: TestClient, db_session: Session):
        compliance, _, comp_hdr = _create_test_user(client, db_session, "comp_f39", ["compliance_officer"])
        target_user, _, _ = _create_test_user(client, db_session, "target_f39", ["client"])

        # 1. Place legal hold
        hold_res = client.post(
            "/api/v1/admin/retention-holds",
            json={
                "hold_type": "legal_hold",
                "target_entity_type": "user",
                "target_entity_id": str(target_user.id),
                "reason": "High Court Civil Suit No. 104 of 2026 pending adjudication.",
            },
            headers=comp_hdr,
        )
        assert hold_res.status_code == 201
        hold_data = hold_res.json()["data"]
        assert hold_data["is_active"] is True
        assert hold_data["hold_reference"].startswith("HOLD-LIT-")

        # 2. Release hold
        hold_id = hold_data["id"]
        rel_res = client.patch(
            f"/api/v1/admin/retention-holds/{hold_id}/release",
            json={"release_justification": "Matter formally settled by consent decree."},
            headers=comp_hdr,
        )
        assert rel_res.status_code == 200
        assert rel_res.json()["data"]["is_active"] is False

    def test_active_hold_strictly_rejects_dsr_erasure(self, client: TestClient, db_session: Session):
        compliance, _, _ = _create_test_user(client, db_session, "comp_f40", ["compliance_officer"])
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_f40", ["client"])

        # Place safeguarding hold
        hold_dto = privacy_service.create_retention_hold(
            db=db_session,
            principal=_make_principal(compliance, ["compliance_officer"]),
            request=DataRetentionHoldCreateRequest(
                hold_type="safeguarding_hold",
                target_entity_type="user",
                target_entity_id=client_user.id,
                reason="Active Child Endangerment protective investigation.",
            ),
        )

        # Client submits erasure request -> immediately rejected due to active hold
        dsr_res = client.post(
            "/api/v1/admin/dsr",
            json={"request_type": "erasure", "details": "Please delete my account and data."},
            headers=client_hdr,
        )
        assert dsr_res.status_code == 201
        dsr_data = dsr_res.json()["data"]
        assert dsr_data["status"] == "rejected"
        assert hold_dto.hold_reference in dsr_data["rejection_reason"]


# =============================================================================
# Feature 38: Lawful Account Erasure & Pseudonymization
# =============================================================================

class TestF38LawfulAccountErasureAndPseudonymization:
    """Feature 38: Lawful account erasure via pseudonymization, session revocation, and lifecycle logging."""

    def test_execute_account_erasure_pseudonymizes_identity_and_revokes_sessions(
        self, client: TestClient, db_session: Session
    ):
        compliance, _, comp_hdr = _create_test_user(client, db_session, "comp_f38", ["compliance_officer"])
        client_user, _, client_hdr = _create_test_user(client, db_session, "client_f38", ["client"])

        # Submit valid erasure request (no holds active)
        dsr_dto = privacy_service.create_dsr(
            db=db_session,
            principal=_make_principal(client_user, ["client"]),
            request=DataSubjectRequestCreateRequest(request_type="erasure"),
        )
        assert dsr_dto.status == "received"

        # Execute erasure via compliance officer
        exec_res = client.post(
            f"/api/v1/admin/dsr/{dsr_dto.id}/execute-erasure",
            headers=comp_hdr,
        )
        assert exec_res.status_code == 200
        exec_data = exec_res.json()["data"]

        assert exec_data["account_status"] == "deactivated"
        assert "@deleted.psychhub.internal" in exec_data["email_anonymized"]
        assert exec_data["sessions_revoked"] >= 1

        # Check database records
        db_user = db_session.get(User, client_user.id)
        assert db_user.account_status == "deactivated"
        assert db_user.email == exec_data["email_anonymized"]

        # Check DataLifecycleEvent logged
        lifecycle_ev = db_session.get(DataLifecycleEvent, exec_data["lifecycle_event_id"])
        assert lifecycle_ev is not None
        assert lifecycle_ev.lifecycle_action == "anonymized"
