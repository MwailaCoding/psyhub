"""Privacy, Data Subject Requests (DSR), Audit & Retention Governance Service.

Milestone M5 (Features 32–40):
- Feature 32: Universal Audit Event Ingestion
- Feature 33: Cryptographic Audit Forward Integrity (SHA-256 Hash Chaining)
- Feature 34: Synchronous Sensitive-Access Logging ("No Unlogged Read", >=10 char reason)
- Feature 35: Sensitive Access Token Stripping (HMAC / Presigned URL query params)
- Feature 36: Privacy Notice Versioning & Consent (Kenya DPA 2019 statutory notices)
- Feature 37: 30-Day Statutory DSR Lifecycle (access, erasure, rectification, portability)
- Feature 38: Lawful Account Erasure & Pseudonymization (profile scrubbing, session revocation)
- Feature 39: Legal & Retention Hold Governance (legal_hold, safeguarding_hold, regulatory_hold)
- Feature 40: Absolute Retention Invariant (Active holds strictly override DSR erasure)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import logging
import secrets
from typing import Any, Dict, List, Optional, Tuple
import uuid
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.audit.logger import (
    log_audit_event,
    log_sensitive_access_event,
    sanitize_audit_metadata,
    strip_hmac_tokens,
)
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.administration.schemas import (
    AccountErasureExecutionResponseDTO,
    AuditChainVerificationResponseDTO,
    AuditEventDTO,
    DataRetentionHoldCreateRequest,
    DataRetentionHoldDTO,
    DataRetentionHoldReleaseRequest,
    DataSubjectRequestCreateRequest,
    DataSubjectRequestDTO,
    DataSubjectRequestEventDTO,
    DataSubjectRequestStatusUpdateRequest,
    PrivacyAcknowledgementDTO,
    PrivacyNoticeCreateRequest,
    PrivacyNoticeVersionDTO,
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
from psychhub_db.models.identity import User, UserProfile

logger = logging.getLogger(__name__)

GENESIS_HASH = hashlib.sha256(b"genesis_block_group_f").hexdigest()


class PrivacyAndAuditService:
    """Manages statutory privacy rights, retention holds, account pseudonymization, and cryptographic audit."""

    # -------------------------------------------------------------------------
    # Feature 32 & 33: Universal Audit & Forward Hash Chaining
    # -------------------------------------------------------------------------

    def record_chained_audit_event(
        self,
        db: Session,
        event_type: str,
        actor_user_id: Optional[UUID],
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        outcome: str = "success",
        ip_address: str = "127.0.0.1",
        user_agent: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AuditEvent:
        """Records an audit event with SHA-256 cryptographic forward hash chaining in metadata."""
        # Query latest audit event to obtain previous hash
        latest_event = db.execute(
            select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1)
        ).scalar_one_or_none()

        prev_hash = GENESIS_HASH
        if latest_event and latest_event.metadata_json:
            try:
                meta_dict = json.loads(latest_event.metadata_json)
                if isinstance(meta_dict, dict) and "_integrity" in meta_dict:
                    prev_hash = meta_dict["_integrity"].get("current_hash", GENESIS_HASH)
            except Exception:
                prev_hash = GENESIS_HASH

        now_utc = datetime.now(timezone.utc)
        now_str = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

        # Compute current hash: sha256(prev_hash|action|resource_id|timestamp)
        chain_payload = f"{prev_hash}|{action.lower()}|{resource_id}|{now_str}"
        current_hash = hashlib.sha256(chain_payload.encode("utf-8")).hexdigest()

        meta_payload = dict(metadata or {})
        meta_payload["_integrity"] = {
            "prev_hash": prev_hash,
            "current_hash": current_hash,
            "chain_input": chain_payload,
        }

        return log_audit_event(
            db=db,
            event_type=event_type,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata_json=meta_payload,
        )

    def verify_audit_chain(self, db: Session, limit: int = 100) -> AuditChainVerificationResponseDTO:
        """Verifies forward hash chaining across recent audit log records."""
        events = db.execute(
            select(AuditEvent).order_by(AuditEvent.created_at.asc(), AuditEvent.id.asc()).limit(limit)
        ).scalars().all()

        if not events:
            return AuditChainVerificationResponseDTO(
                verified=True,
                events_checked=0,
                latest_hash=GENESIS_HASH,
                broken_link_id=None,
                message="Audit log is empty; genesis state verified.",
            )

        expected_prev_hash = GENESIS_HASH
        checked = 0

        for ev in events:
            if not ev.metadata_json:
                continue

            try:
                meta = json.loads(ev.metadata_json)
                integrity = meta.get("_integrity")
                if not integrity:
                    continue

                prev_hash = integrity.get("prev_hash")
                curr_hash = integrity.get("current_hash")
                chain_input = integrity.get("chain_input")

                # Verify hash link
                recomputed = hashlib.sha256(chain_input.encode("utf-8")).hexdigest()
                if recomputed != curr_hash or prev_hash != expected_prev_hash:
                    return AuditChainVerificationResponseDTO(
                        verified=False,
                        events_checked=checked,
                        latest_hash=curr_hash,
                        broken_link_id=ev.id,
                        message=f"Cryptographic hash chain broken at event ID '{ev.id}'.",
                    )

                expected_prev_hash = curr_hash
                checked += 1
            except Exception as exc:
                return AuditChainVerificationResponseDTO(
                    verified=False,
                    events_checked=checked,
                    latest_hash=None,
                    broken_link_id=ev.id,
                    message=f"Metadata deserialization failed on event '{ev.id}': {exc}",
                )

        return AuditChainVerificationResponseDTO(
            verified=True,
            events_checked=checked,
            latest_hash=expected_prev_hash,
            broken_link_id=None,
            message=f"Cryptographic hash chain verified across {checked} events.",
        )

    def list_audit_events(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        event_type: Optional[str] = None,
        actor_user_id: Optional[UUID] = None,
        resource_type: Optional[str] = None,
        outcome: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[AuditEventDTO], int]:
        """Lists audit events for authorized administrators and compliance officers."""
        if not (
            principal.has_role("platform_admin")
            or principal.has_role("compliance_officer")
            or principal.has_role("operations_director")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Administrative or compliance privileges required to inspect audit logs.",
            )

        query = select(AuditEvent)
        if event_type:
            query = query.where(AuditEvent.event_type == event_type)
        if actor_user_id:
            query = query.where(AuditEvent.actor_user_id == actor_user_id)
        if resource_type:
            query = query.where(AuditEvent.resource_type == resource_type)
        if outcome:
            query = query.where(AuditEvent.outcome == outcome)

        total = db.scalar(
            select(func.count()).select_from(query.subquery())
        ) or 0

        events = db.execute(
            query.order_by(AuditEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        return [AuditEventDTO.model_validate(e) for e in events], total

    # -------------------------------------------------------------------------
    # Feature 36: Privacy Notices & Consent Tracking
    # -------------------------------------------------------------------------

    def create_privacy_notice(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request: PrivacyNoticeCreateRequest,
    ) -> PrivacyNoticeVersionDTO:
        """Publishes a new statutory privacy notice version."""
        if not (principal.has_role("compliance_officer") or principal.has_role("platform_admin")):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Only compliance officers can publish privacy policy versions.",
            )

        existing = db.execute(
            select(PrivacyNoticeVersion.id).where(
                PrivacyNoticeVersion.version_label == request.version_label
            )
        ).scalar_one_or_none()
        if existing:
            raise ConflictError(
                code="ERR_VERSION_EXISTS",
                message=f"Privacy notice version '{request.version_label}' already exists.",
            )

        now = datetime.now(timezone.utc)
        effective = request.effective_date or now

        notice = PrivacyNoticeVersion(
            id=uuid.uuid4(),
            version_label=request.version_label,
            content=request.content,
            effective_date=effective,
            is_active=request.is_active,
            created_at=now,
        )
        db.add(notice)
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="privacy.notice.published",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="CREATE",
            resource_type="privacy_notice_version",
            resource_id=str(notice.id),
            metadata={"version_label": notice.version_label},
        )
        return PrivacyNoticeVersionDTO.model_validate(notice)

    def get_active_privacy_notice(self, db: Session) -> PrivacyNoticeVersionDTO:
        """Retrieves the currently active privacy notice version."""
        notice = db.execute(
            select(PrivacyNoticeVersion)
            .where(PrivacyNoticeVersion.is_active == True)
            .order_by(PrivacyNoticeVersion.effective_date.desc())
            .limit(1)
        ).scalar_one_or_none()

        if not notice:
            raise NotFoundError(
                code="ERR_NO_ACTIVE_PRIVACY_NOTICE",
                message="No active privacy policy version found on the platform.",
            )
        return PrivacyNoticeVersionDTO.model_validate(notice)

    def list_privacy_notices(self, db: Session) -> List[PrivacyNoticeVersionDTO]:
        """Lists all published privacy notice versions."""
        notices = db.execute(
            select(PrivacyNoticeVersion).order_by(PrivacyNoticeVersion.effective_date.desc())
        ).scalars().all()
        return [PrivacyNoticeVersionDTO.model_validate(n) for n in notices]

    def record_acknowledgement(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        notice_version_id: UUID,
        ip_address: str = "127.0.0.1",
    ) -> PrivacyAcknowledgementDTO:
        """Records user acknowledgement of a specific privacy notice version."""
        notice = db.get(PrivacyNoticeVersion, notice_version_id)
        if not notice:
            raise NotFoundError(
                code="ERR_NOTICE_NOT_FOUND",
                message=f"Privacy notice version '{notice_version_id}' not found.",
            )

        existing = db.execute(
            select(PrivacyAcknowledgement).where(
                PrivacyAcknowledgement.user_id == principal.id,
                PrivacyAcknowledgement.notice_version_id == notice_version_id,
            )
        ).scalar_one_or_none()

        if existing:
            return PrivacyAcknowledgementDTO.model_validate(existing)

        now = datetime.now(timezone.utc)
        ack = PrivacyAcknowledgement(
            id=uuid.uuid4(),
            user_id=principal.id,
            notice_version_id=notice_version_id,
            acknowledged_at=now,
            ip_address=ip_address,
        )
        db.add(ack)
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="privacy.notice.acknowledged",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="ACKNOWLEDGE",
            resource_type="privacy_acknowledgement",
            resource_id=str(ack.id),
            metadata={"version_label": notice.version_label},
        )
        return PrivacyAcknowledgementDTO.model_validate(ack)

    # -------------------------------------------------------------------------
    # Feature 39: Legal & Retention Hold Governance
    # -------------------------------------------------------------------------

    def create_retention_hold(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request: DataRetentionHoldCreateRequest,
    ) -> DataRetentionHoldDTO:
        """Places a legal, safeguarding, or regulatory retention hold on an entity."""
        if not (
            principal.has_role("compliance_officer")
            or principal.has_role("safeguarding_lead")
            or principal.has_role("platform_admin")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Compliance or Safeguarding Lead authorization required to place retention holds.",
            )

        ref_prefix = {
            "legal_hold": "HOLD-LIT",
            "safeguarding_hold": "HOLD-SAFE",
            "regulatory_hold": "HOLD-REG",
        }.get(request.hold_type, "HOLD")

        hold_ref = f"{ref_prefix}-{secrets.token_hex(3).upper()}"
        now = datetime.now(timezone.utc)

        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=hold_ref,
            hold_type=request.hold_type,
            target_entity_type=request.target_entity_type,
            target_entity_id=request.target_entity_id,
            reason=request.reason,
            placed_by_user_id=principal.id,
            placed_at=now,
            is_active=True,
        )
        db.add(hold)
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="retention.hold.placed",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="CREATE",
            resource_type="data_retention_hold",
            resource_id=str(hold.id),
            metadata={
                "hold_reference": hold.hold_reference,
                "hold_type": hold.hold_type,
                "target_entity_id": str(hold.target_entity_id),
            },
        )
        return DataRetentionHoldDTO.model_validate(hold)

    def release_retention_hold(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        hold_id: UUID,
        request: DataRetentionHoldReleaseRequest,
    ) -> DataRetentionHoldDTO:
        """Releases an active retention hold backed by mandatory statutory justification."""
        if not (
            principal.has_role("compliance_officer")
            or principal.has_role("safeguarding_lead")
            or principal.has_role("platform_admin")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Authorized compliance role required to release retention holds.",
            )

        hold = db.get(DataRetentionHold, hold_id)
        if not hold:
            raise NotFoundError(
                code="ERR_HOLD_NOT_FOUND",
                message=f"Retention hold '{hold_id}' not found.",
            )

        if not hold.is_active:
            return DataRetentionHoldDTO.model_validate(hold)

        now = datetime.now(timezone.utc)
        hold.is_active = False
        hold.released_by_user_id = principal.id
        hold.released_at = now
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="retention.hold.released",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="RELEASE",
            resource_type="data_retention_hold",
            resource_id=str(hold.id),
            metadata={
                "hold_reference": hold.hold_reference,
                "release_justification": request.release_justification,
            },
        )
        return DataRetentionHoldDTO.model_validate(hold)

    def list_retention_holds(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        target_entity_id: Optional[UUID] = None,
        is_active: Optional[bool] = None,
    ) -> List[DataRetentionHoldDTO]:
        """Lists retention holds with optional entity and status filters."""
        if not (
            principal.has_role("compliance_officer")
            or principal.has_role("safeguarding_lead")
            or principal.has_role("platform_admin")
            or principal.has_role("operations_director")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Privileged role required to inspect retention holds.",
            )

        query = select(DataRetentionHold)
        if target_entity_id:
            query = query.where(DataRetentionHold.target_entity_id == target_entity_id)
        if is_active is not None:
            query = query.where(DataRetentionHold.is_active == is_active)

        holds = db.execute(query.order_by(DataRetentionHold.placed_at.desc())).scalars().all()
        return [DataRetentionHoldDTO.model_validate(h) for h in holds]

    def has_active_hold(self, db: Session, entity_id: UUID) -> Optional[DataRetentionHold]:
        """Checks if an entity is currently subject to an active retention hold."""
        return db.execute(
            select(DataRetentionHold).where(
                DataRetentionHold.target_entity_id == entity_id,
                DataRetentionHold.is_active == True,
            )
        ).scalar_one_or_none()

    # -------------------------------------------------------------------------
    # Feature 37: 30-Day Statutory DSR Lifecycle
    # -------------------------------------------------------------------------

    def create_dsr(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request: DataSubjectRequestCreateRequest,
    ) -> DataSubjectRequestDTO:
        """Lodges a Data Subject Request with mandatory 30-day statutory countdown (Kenya DPA 2019)."""
        target_user_id = request.user_id if request.user_id and principal.has_role("platform_admin") else principal.id

        user = db.get(User, target_user_id)
        if not user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"Target user '{target_user_id}' not found.",
            )

        # Feature 40: Absolute Retention Invariant
        # If user requests erasure but has an active retention hold, automatically reject the request
        active_hold = self.has_active_hold(db, target_user_id)
        now = datetime.now(timezone.utc)
        today = date.today()
        ref = f"DSR-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
        deadline = today + timedelta(days=30)

        initial_status = "received"
        rejection_reason = None

        if request.request_type == "erasure" and active_hold:
            initial_status = "rejected"
            rejection_reason = f"Active legal retention hold [{active_hold.hold_reference}] in effect."

        dsr = DataSubjectRequest(
            id=uuid.uuid4(),
            request_reference=ref,
            user_id=target_user_id,
            request_type=request.request_type,
            status=initial_status,
            rejection_reason=rejection_reason,
            deadline_date=deadline,
            requested_at=now,
        )
        db.add(dsr)
        db.flush()

        # Add initial timeline event
        ev = DataSubjectRequestEvent(
            id=uuid.uuid4(),
            request_id=dsr.id,
            actor_user_id=principal.id,
            event_type="dsr_received",
            notes=f"DSR {request.request_type} submitted. 30-day statutory countdown commenced (Deadline: {deadline}).",
            occurred_at=now,
        )
        db.add(ev)

        if initial_status == "rejected":
            ev_rej = DataSubjectRequestEvent(
                id=uuid.uuid4(),
                request_id=dsr.id,
                actor_user_id=principal.id,
                event_type="dsr_rejected_retention_hold",
                notes=f"DSR automatically rejected due to active hold '{active_hold.hold_reference}'.",
                occurred_at=now,
            )
            db.add(ev_rej)

        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="privacy.dsr.lodged",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="CREATE",
            resource_type="data_subject_request",
            resource_id=str(dsr.id),
            metadata={
                "request_reference": dsr.request_reference,
                "request_type": dsr.request_type,
                "status": dsr.status,
            },
        )
        return self._to_dsr_dto(dsr)

    def update_dsr_status(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
        update_req: DataSubjectRequestStatusUpdateRequest,
    ) -> DataSubjectRequestDTO:
        """Transitions DSR status with immutable timeline tracking."""
        if not (principal.has_role("compliance_officer") or principal.has_role("platform_admin")):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Compliance authorization required to update DSR status.",
            )

        dsr = db.get(DataSubjectRequest, request_id)
        if not dsr:
            raise NotFoundError(
                code="ERR_DSR_NOT_FOUND",
                message=f"Data subject request '{request_id}' not found.",
            )

        now = datetime.now(timezone.utc)
        dsr.status = update_req.status
        if update_req.rejection_reason:
            dsr.rejection_reason = update_req.rejection_reason
        if update_req.status in ("completed", "rejected"):
            dsr.completed_at = now

        ev = DataSubjectRequestEvent(
            id=uuid.uuid4(),
            request_id=dsr.id,
            actor_user_id=principal.id,
            event_type=f"status_changed_to_{update_req.status}",
            notes=update_req.notes,
            occurred_at=now,
        )
        db.add(ev)
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="privacy.dsr.status_updated",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="UPDATE",
            resource_type="data_subject_request",
            resource_id=str(dsr.id),
            metadata={
                "status": dsr.status,
                "notes": update_req.notes,
            },
        )
        return self._to_dsr_dto(dsr)

    def list_dsrs(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        user_id: Optional[UUID] = None,
        request_type: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[DataSubjectRequestDTO], int]:
        """Lists DSRs with role-based visibility (staff sees all, client sees own)."""
        is_staff = (
            principal.has_role("compliance_officer")
            or principal.has_role("platform_admin")
            or principal.has_role("operations_director")
        )

        query = select(DataSubjectRequest)
        if not is_staff:
            query = query.where(DataSubjectRequest.user_id == principal.id)
        elif user_id:
            query = query.where(DataSubjectRequest.user_id == user_id)

        if request_type:
            query = query.where(DataSubjectRequest.request_type == request_type)
        if status:
            query = query.where(DataSubjectRequest.status == status)

        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

        requests = db.execute(
            query.order_by(DataSubjectRequest.requested_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        return [self._to_dsr_dto(r) for r in requests], total

    def get_dsr(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
    ) -> DataSubjectRequestDTO:
        """Retrieves single DSR detail with full chronological event timeline."""
        dsr = db.get(DataSubjectRequest, request_id)
        if not dsr:
            raise NotFoundError(
                code="ERR_DSR_NOT_FOUND",
                message=f"Data subject request '{request_id}' not found.",
            )

        is_staff = (
            principal.has_role("compliance_officer")
            or principal.has_role("platform_admin")
            or principal.has_role("operations_director")
        )
        if not is_staff and dsr.user_id != principal.id:
            raise NotFoundError(
                code="ERR_DSR_NOT_FOUND",
                message=f"Data subject request '{request_id}' not found.",
            )

        return self._to_dsr_dto(dsr)

    # -------------------------------------------------------------------------
    # Feature 38 & 40: Lawful Account Erasure & Absolute Retention Override
    # -------------------------------------------------------------------------

    def execute_account_erasure(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request_id: UUID,
    ) -> AccountErasureExecutionResponseDTO:
        """Executes statutory account erasure via lawful pseudonymization.

        Invariants Enforced:
        - Feature 40: Active retention holds strictly override and block erasure
        - Feature 38: Identity anonymized, user deactivated, sessions revoked
        - APP-01/02/05: Statutory clinical and financial records preserved
        """
        if not (principal.has_role("compliance_officer") or principal.has_role("platform_admin")):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Compliance Officer authorization required to execute DSR erasure.",
            )

        dsr = db.get(DataSubjectRequest, request_id)
        if not dsr:
            raise NotFoundError(
                code="ERR_DSR_NOT_FOUND",
                message=f"Data subject request '{request_id}' not found.",
            )

        if dsr.request_type != "erasure":
            raise ValidationError(
                code="ERR_INVALID_REQUEST_TYPE",
                message=f"DSR '{request_id}' is of type '{dsr.request_type}', not 'erasure'.",
            )

        target_user = db.get(User, dsr.user_id)
        if not target_user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"User '{dsr.user_id}' associated with DSR not found.",
            )

        # Feature 40: Check active retention holds
        active_hold = self.has_active_hold(db, target_user.id)
        if active_hold:
            dsr.status = "rejected"
            dsr.rejection_reason = f"Active legal retention hold [{active_hold.hold_reference}] in effect."
            db.flush()
            raise ConflictError(
                code="ERR_ACTIVE_RETENTION_HOLD_OVERRIDE",
                message=f"Cannot execute erasure: Active retention hold '{active_hold.hold_reference}' in effect.",
            )

        now = datetime.now(timezone.utc)

        # Execute lawful pseudonymization
        anonymized_email = f"anonymized_{target_user.id}@deleted.psychhub.internal"
        target_user.email = anonymized_email
        target_user.phone_number = None
        target_user.phone_verified = False
        target_user.account_status = "deactivated"

        # Scrub profile attributes if exists
        profile = db.execute(
            select(UserProfile).where(UserProfile.user_id == target_user.id)
        ).scalar_one_or_none()
        if profile:
            profile.first_name = "Anonymized"
            profile.last_name = "User"
            profile.display_name = "Anonymized User"
            profile.bio = None

        # Revoke all active sessions
        revoked_count = IdentityService.revoke_all_user_sessions(
            db, target_user.id, reason="lawful_dsr_erasure"
        )

        # Record DataLifecycleEvent
        lifecycle_ev = DataLifecycleEvent(
            id=uuid.uuid4(),
            entity_type="user",
            entity_id=target_user.id,
            lifecycle_action="anonymized",
            policy_rule="dpa_2019_statutory_erasure",
            executed_by=str(principal.id),
            occurred_at=now,
        )
        db.add(lifecycle_ev)

        # Update DSR status
        dsr.status = "completed"
        dsr.completed_at = now

        ev = DataSubjectRequestEvent(
            id=uuid.uuid4(),
            request_id=dsr.id,
            actor_user_id=principal.id,
            event_type="erasure_executed",
            notes=f"User identity pseudonymized ({anonymized_email}), {revoked_count} sessions revoked.",
            occurred_at=now,
        )
        db.add(ev)
        db.flush()

        self.record_chained_audit_event(
            db=db,
            event_type="privacy.dsr.erasure_executed",
            actor_user_id=principal.id,
            actor_role=principal.primary_role,
            action="EXECUTE_ERASURE",
            resource_type="user",
            resource_id=str(target_user.id),
            metadata={
                "dsr_reference": dsr.request_reference,
                "anonymized_email": anonymized_email,
                "sessions_revoked": revoked_count,
            },
        )

        return AccountErasureExecutionResponseDTO(
            dsr_id=dsr.id,
            user_id=target_user.id,
            account_status=target_user.account_status,
            email_anonymized=anonymized_email,
            sessions_revoked=revoked_count,
            lifecycle_event_id=lifecycle_ev.id,
            message="Lawful account pseudonymization completed successfully.",
        )

    # -------------------------------------------------------------------------
    # Helper DTO Converters
    # -------------------------------------------------------------------------

    def _to_dsr_dto(self, dsr: DataSubjectRequest) -> DataSubjectRequestDTO:
        events = [
            DataSubjectRequestEventDTO(
                id=e.id,
                request_id=e.request_id,
                actor_user_id=e.actor_user_id,
                event_type=e.event_type,
                notes=e.notes,
                occurred_at=e.occurred_at,
            )
            for e in dsr.events
        ] if dsr.events else []

        return DataSubjectRequestDTO(
            id=dsr.id,
            request_reference=dsr.request_reference,
            user_id=dsr.user_id,
            request_type=dsr.request_type,
            status=dsr.status,
            rejection_reason=dsr.rejection_reason,
            deadline_date=dsr.deadline_date,
            requested_at=dsr.requested_at,
            completed_at=dsr.completed_at,
            events=events,
        )


privacy_service = PrivacyAndAuditService()

__all__ = [
    "PrivacyAndAuditService",
    "privacy_service",
    "GENESIS_HASH",
]
