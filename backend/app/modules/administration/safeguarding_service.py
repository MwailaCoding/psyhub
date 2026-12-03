"""Safeguarding Domain Service (Milestone M3, Features 21–25).

Implements air-gapped safeguarding operations:
- Isolated case boundary & Row-Level Security (RLS)
- Dedicated lead oversight vs case-assigned officer access
- Private evidence metadata & presigned R2 storage with token stripping
- Atomic multi-table blind escalation protocol
- Immutable chronological timeline events & statutory reporting
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import secrets
from typing import Any, Dict, List, Optional, Tuple
import uuid
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.audit.logger import log_sensitive_access_event, strip_hmac_tokens
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.storage import (
    PresignedDownloadRequest,
    PresignedUploadRequest,
    StorageClassificationEnum,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from backend.app.modules.administration.schemas import (
    CrisisInterventionRequest,
    SafeguardingAssignmentDTO,
    SafeguardingAssignmentRequest,
    SafeguardingCaseCreateRequest,
    SafeguardingCaseDTO,
    SafeguardingCaseUpdateRequest,
    SafeguardingEventCreateRequest,
    SafeguardingEventDTO,
    SafeguardingEvidenceCreateRequest,
    SafeguardingEvidenceDTO,
    StatutoryEscalationRequest,
    TicketBlindEscalationResponseDTO,
)
from psychhub_db.models.administration import (
    AdministrativeAction,
    SafeguardingAssignment,
    SafeguardingCase,
    SafeguardingEvent,
    SafeguardingEvidence,
    SupportTicket,
    TicketMessage,
)
from psychhub_db.models.audit import DataRetentionHold
from psychhub_db.models.identity import Role, User, UserRole


class SafeguardingService:
    """Air-gapped safeguarding business service enforcing RLS and confidentiality."""

    def generate_case_reference(self, db: Session, prefix: str = "SG") -> str:
        """Generates collision-resistant unique reference (e.g. SG-YYYYMMDD-XXXX)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = secrets.token_hex(2).upper()  # 4 hex chars
            ref = f"{prefix}-{date_str}-{suffix}"
            exists = db.execute(
                select(SafeguardingCase.id).where(SafeguardingCase.case_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        return f"{prefix}-{date_str}-{uuid.uuid4().hex[:4].upper()}"

    # -------------------------------------------------------------------------
    # RLS & Case Boundary
    # -------------------------------------------------------------------------

    def _verify_officer_assignment(
        self, db: Session, case_id: UUID, officer_id: UUID
    ) -> bool:
        """Checks if a safeguarding officer is actively assigned to this case."""
        stmt = select(SafeguardingAssignment.id).where(
            SafeguardingAssignment.case_id == case_id,
            SafeguardingAssignment.officer_user_id == officer_id,
            SafeguardingAssignment.is_active.is_(True),
        )
        return db.execute(stmt).scalar_one_or_none() is not None

    def _case_to_dto(
        self, db: Session, case: SafeguardingCase
    ) -> SafeguardingCaseDTO:
        assignments = (
            db.execute(
                select(SafeguardingAssignment)
                .where(SafeguardingAssignment.case_id == case.id)
                .order_by(SafeguardingAssignment.assigned_at.desc())
            )
            .scalars()
            .all()
        )
        evidence_items = (
            db.execute(
                select(SafeguardingEvidence)
                .where(SafeguardingEvidence.case_id == case.id)
                .order_by(SafeguardingEvidence.uploaded_at.desc())
            )
            .scalars()
            .all()
        )
        events = (
            db.execute(
                select(SafeguardingEvent)
                .where(SafeguardingEvent.case_id == case.id)
                .order_by(SafeguardingEvent.occurred_at.asc())
            )
            .scalars()
            .all()
        )

        return SafeguardingCaseDTO(
            id=case.id,
            case_reference=case.case_reference,
            affected_user_id=case.affected_user_id,
            reporter_user_id=case.reporter_user_id,
            risk_level=case.risk_level,
            incident_category=case.incident_category,
            summary=case.summary,
            status=case.status,
            resolution_notes=case.resolution_notes,
            opened_at=case.opened_at,
            closed_at=case.closed_at,
            created_at=case.created_at,
            updated_at=case.updated_at,
            assignments=[
                SafeguardingAssignmentDTO(
                    id=a.id,
                    case_id=a.case_id,
                    officer_user_id=a.officer_user_id,
                    assigned_by_user_id=a.assigned_by_user_id,
                    role_in_case=a.role_in_case,
                    is_active=a.is_active,
                    assigned_at=a.assigned_at,
                )
                for a in assignments
            ],
            evidence_items=[
                SafeguardingEvidenceDTO(
                    id=e.id,
                    case_id=e.case_id,
                    storage_ref=e.storage_ref,
                    description=e.description,
                    mime_type=e.mime_type,
                    file_size_bytes=e.file_size_bytes,
                    sha256_checksum=e.sha256_checksum,
                    uploaded_by_user_id=e.uploaded_by_user_id,
                    uploaded_at=e.uploaded_at,
                )
                for e in evidence_items
            ],
            events=[
                SafeguardingEventDTO(
                    id=ev.id,
                    case_id=ev.case_id,
                    event_type=ev.event_type,
                    actor_user_id=ev.actor_user_id,
                    details=ev.details,
                    occurred_at=ev.occurred_at,
                )
                for ev in events
            ],
        )

    def create_case(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        request: SafeguardingCaseCreateRequest,
    ) -> SafeguardingCaseDTO:
        """Opens a new confidential safeguarding case."""
        if not (
            principal.has_role("safeguarding_lead")
            or principal.has_role("safeguarding_officer")
        ):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Safeguarding Unit authorization required.",
            )

        affected = db.get(User, request.affected_user_id)
        if not affected:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"Affected user '{request.affected_user_id}' does not exist.",
            )

        ref = self.generate_case_reference(db, prefix="SG")
        now = datetime.now(timezone.utc)
        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=ref,
            affected_user_id=request.affected_user_id,
            reporter_user_id=request.reporter_user_id or principal.id,
            risk_level=request.risk_level,
            incident_category=request.incident_category,
            summary=request.summary,
            status="opened",
            opened_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(case)

        # Initial immutable case created event
        initial_event = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="case_created",
            actor_user_id=principal.id,
            details=f"Case opened with risk level '{request.risk_level}'.",
            occurred_at=now,
        )
        db.add(initial_event)

        # If created by an officer, self-assign as lead_officer
        if principal.has_role("safeguarding_officer") and not principal.has_role("safeguarding_lead"):
            assign = SafeguardingAssignment(
                id=uuid.uuid4(),
                case_id=case.id,
                officer_user_id=principal.id,
                assigned_by_user_id=principal.id,
                role_in_case="lead_officer",
                is_active=True,
                assigned_at=now,
            )
            db.add(assign)

        db.flush()
        return self._case_to_dto(db, case)

    def list_cases(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        status: Optional[str] = None,
        risk_level: Optional[str] = None,
        affected_user_id: Optional[UUID] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[SafeguardingCaseDTO], int]:
        """Lists cases enforcing RLS:

        - safeguarding_lead: views all platform cases
        - safeguarding_officer: views ONLY cases where active assignment exists for caller
        - all other roles: receives 403 Forbidden
        """
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Safeguarding Unit authorization required. Air-gapped boundary enforced.",
            )

        stmt = select(SafeguardingCase)

        if not is_lead and is_officer:
            # Enforce Row-Level Security for officers: only assigned cases
            stmt = stmt.join(
                SafeguardingAssignment,
                (SafeguardingAssignment.case_id == SafeguardingCase.id)
                & (SafeguardingAssignment.officer_user_id == principal.id)
                & (SafeguardingAssignment.is_active.is_(True)),
            )

        if status:
            stmt = stmt.where(SafeguardingCase.status == status)
        if risk_level:
            stmt = stmt.where(SafeguardingCase.risk_level == risk_level)
        if affected_user_id:
            stmt = stmt.where(SafeguardingCase.affected_user_id == affected_user_id)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.execute(count_stmt).scalar_one()

        cases = (
            db.execute(
                stmt.order_by(SafeguardingCase.opened_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [self._case_to_dto(db, c) for c in cases], total

    def get_case(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        access_reason: Optional[str] = None,
        ip_address: str = "127.0.0.1",
    ) -> SafeguardingCaseDTO:
        """Retrieves confidential case by ID with RLS isolation and sensitive access audit."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        # Enforce RLS for officer
        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        if access_reason is not None and len(access_reason.strip()) < 10:
            raise ValidationError(
                code="ERR_ACCESS_REASON_REQUIRED",
                message="Sensitive access justification must be at least 10 characters when supplied.",
            )

        effective_reason = (
            access_reason.strip()
            if access_reason and len(access_reason.strip()) >= 10
            else "Authorized safeguarding unit case detail inspection"
        )
        log_sensitive_access_event(
            db=db,
            accessor_user_id=principal.id,
            accessor_role="safeguarding_lead" if is_lead else "safeguarding_officer",
            target_data_domain="safeguarding",
            target_record_id=case.id,
            access_reason=effective_reason,
            ip_address=ip_address,
            action_type="read",
        )

        return self._case_to_dto(db, case)

    def update_case(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingCaseUpdateRequest,
    ) -> SafeguardingCaseDTO:
        """Mutates status, risk level, or resolution notes, logging an immutable timeline event."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        changes = []
        now = datetime.now(timezone.utc)

        if request.risk_level and request.risk_level != case.risk_level:
            changes.append(f"Risk level changed from '{case.risk_level}' to '{request.risk_level}'")
            case.risk_level = request.risk_level

        if request.status and request.status != case.status:
            changes.append(f"Status changed from '{case.status}' to '{request.status}'")
            case.status = request.status
            if request.status in ("resolved", "closed"):
                case.closed_at = now

        if request.resolution_notes:
            case.resolution_notes = request.resolution_notes
            changes.append("Resolution notes updated.")

        case.updated_at = now

        if changes:
            ev = SafeguardingEvent(
                id=uuid.uuid4(),
                case_id=case.id,
                event_type="status_changed",
                actor_user_id=principal.id,
                details="; ".join(changes),
                occurred_at=now,
            )
            db.add(ev)

        db.flush()
        return self._case_to_dto(db, case)

    def assign_officer(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingAssignmentRequest,
    ) -> SafeguardingAssignmentDTO:
        """Assigns or updates an officer assignment (Safeguarding Lead authority required)."""
        if not principal.has_role("safeguarding_lead"):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Assignment authority requires Safeguarding Lead role.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        target_officer = db.get(User, request.officer_user_id)
        if not target_officer:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"Target officer '{request.officer_user_id}' not found.",
            )

        target_roles = (
            db.execute(
                select(Role.name)
                .join(UserRole, Role.id == UserRole.role_id)
                .where(UserRole.user_id == request.officer_user_id)
            )
            .scalars()
            .all()
        )

        if not any(r in ("safeguarding_lead", "safeguarding_officer") for r in target_roles):
            raise ValidationError(
                code="ERR_INVALID_OFFICER_ROLE",
                message="Target assignee must hold 'safeguarding_officer' or 'safeguarding_lead' role.",
            )

        now = datetime.now(timezone.utc)

        # Check existing assignment for this officer on this case (due to uq_sg_assign_case_officer)
        existing = db.execute(
            select(SafeguardingAssignment).where(
                SafeguardingAssignment.case_id == case.id,
                SafeguardingAssignment.officer_user_id == request.officer_user_id,
            )
        ).scalar_one_or_none()

        if existing:
            existing.role_in_case = request.role_in_case
            existing.is_active = True
            existing.assigned_at = now
            assignment = existing
        else:
            assignment = SafeguardingAssignment(
                id=uuid.uuid4(),
                case_id=case.id,
                officer_user_id=request.officer_user_id,
                assigned_by_user_id=principal.id,
                role_in_case=request.role_in_case,
                is_active=True,
                assigned_at=now,
            )
            db.add(assignment)

        ev = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="officer_assigned",
            actor_user_id=principal.id,
            details=f"Officer {request.officer_user_id} assigned as '{request.role_in_case}'.",
            occurred_at=now,
        )
        db.add(ev)

        db.flush()
        return SafeguardingAssignmentDTO(
            id=assignment.id,
            case_id=assignment.case_id,
            officer_user_id=assignment.officer_user_id,
            assigned_by_user_id=assignment.assigned_by_user_id,
            role_in_case=assignment.role_in_case,
            is_active=assignment.is_active,
            assigned_at=assignment.assigned_at,
        )

    # -------------------------------------------------------------------------
    # Private Evidence & Storage
    # -------------------------------------------------------------------------

    async def create_evidence_upload(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingEvidenceCreateRequest,
        storage: StorageProviderProtocol,
        ip_address: str = "127.0.0.1",
    ) -> SafeguardingEvidenceDTO:
        """Registers evidence metadata, generates presigned PUT URL, and logs sensitive access."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        if not request.access_reason or len(request.access_reason.strip()) < 10:
            raise ValidationError(
                code="ERR_JUSTIFICATION_TOO_SHORT",
                message="Sensitive evidence registration requires an access justification of at least 10 characters.",
            )

        file_uuid = uuid.uuid4().hex[:8]
        storage_ref = f"r2://safeguarding-private/{case.id}/{file_uuid}_{request.file_name}"

        # Generate presigned upload URL via proper request object
        upload_request = PresignedUploadRequest(
            classification=StorageClassificationEnum.SAFEGUARDING_EVIDENCE,
            file_name=request.file_name,
            content_type=request.mime_type,
            file_size_bytes=request.file_size_bytes,
            sha256_checksum=request.sha256_checksum,
            owner_user_id=principal.id,
        )
        upload_response = await storage.generate_presigned_upload(upload_request)
        upload_url = upload_response.upload_url

        # Log sensitive access with HMAC tokens stripped
        sanitized_url = strip_hmac_tokens(upload_url)
        log_sensitive_access_event(
            db=db,
            accessor_user_id=principal.id,
            accessor_role="safeguarding_lead" if is_lead else "safeguarding_officer",
            target_data_domain="safeguarding",
            target_record_id=case.id,
            access_reason=f"{request.access_reason} (upload ref: {sanitized_url})",
            ip_address=ip_address,
            action_type="read",
        )

        now = datetime.now(timezone.utc)
        evidence = SafeguardingEvidence(
            id=uuid.uuid4(),
            case_id=case.id,
            storage_ref=storage_ref,
            description=request.description,
            mime_type=request.mime_type,
            file_size_bytes=request.file_size_bytes,
            sha256_checksum=request.sha256_checksum,
            uploaded_by_user_id=principal.id,
            uploaded_at=now,
        )
        db.add(evidence)

        ev = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="evidence_uploaded",
            actor_user_id=principal.id,
            details=f"Evidence registered: {request.file_name} ({request.file_size_bytes} bytes).",
            occurred_at=now,
        )
        db.add(ev)

        db.flush()
        return SafeguardingEvidenceDTO(
            id=evidence.id,
            case_id=evidence.case_id,
            storage_ref=evidence.storage_ref,
            description=evidence.description,
            mime_type=evidence.mime_type,
            file_size_bytes=evidence.file_size_bytes,
            sha256_checksum=evidence.sha256_checksum,
            uploaded_by_user_id=evidence.uploaded_by_user_id,
            uploaded_at=evidence.uploaded_at,
            upload_url=upload_url,
        )

    async def create_evidence_download(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        evidence_id: UUID,
        access_reason: str,
        storage: StorageProviderProtocol,
        ip_address: str = "127.0.0.1",
    ) -> str:
        """Generates presigned GET download URL (15-min TTL) and logs sensitive access with token stripping."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        if not access_reason or len(access_reason.strip()) < 10:
            raise ValidationError(
                code="ERR_JUSTIFICATION_TOO_SHORT",
                message="Sensitive evidence download requires an access justification of at least 10 characters.",
            )

        evidence = db.get(SafeguardingEvidence, evidence_id)
        if not evidence or evidence.case_id != case.id:
            raise NotFoundError(
                code="ERR_EVIDENCE_NOT_FOUND",
                message=f"Evidence item '{evidence_id}' not found for case '{case_id}'.",
            )

        download_request = PresignedDownloadRequest(
            storage_ref=evidence.storage_ref,
            requester_user_id=principal.id,
            purpose_reason=access_reason.strip(),
        )
        download_response = await storage.generate_presigned_download(download_request)
        download_url = download_response.download_url

        # Token stripping before persisting to sensitive access log
        sanitized_url = strip_hmac_tokens(download_url)
        log_sensitive_access_event(
            db=db,
            accessor_user_id=principal.id,
            accessor_role="safeguarding_lead" if is_lead else "safeguarding_officer",
            target_data_domain="safeguarding",
            target_record_id=evidence.id,
            access_reason=f"{access_reason.strip()} (download ref: {sanitized_url})",
            ip_address=ip_address,
            action_type="download",
        )

        ev = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="evidence_downloaded",
            actor_user_id=principal.id,
            details=f"Evidence '{evidence.description}' accessed for inspection.",
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(ev)

        db.flush()
        return download_url

    # -------------------------------------------------------------------------
    # Feature 24: Blind Escalation Protocol
    # -------------------------------------------------------------------------

    def escalate_support_ticket_blind(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        ticket_id: UUID,
        risk_level: str = "high_risk",
        incident_category: str = "crisis",
        escalation_notes: str = "",
    ) -> TicketBlindEscalationResponseDTO:
        """Executes atomic multi-table blind escalation:

        1. Redact support ticket description to '[REDACTED BY SAFEGUARDING COMPLIANCE — TRANSFERRED TO AIR-GAPPED UNIT]'
        2. Set ticket.status = 'closed'
        3. Append internal note message in ticket thread
        4. Insert SafeguardingCase (SG-YYYYMMDD-XXXX)
        5. Insert active DataRetentionHold ('safeguarding_hold')
        6. Insert initial SafeguardingEvent
        7. Return sanitized summary withholding case ID from agent
        """
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise NotFoundError(
                code="ERR_TICKET_NOT_FOUND",
                message=f"SupportTicket '{ticket_id}' not found.",
            )

        if ticket.status == "closed":
            raise ConflictError(
                code="ERR_TICKET_ALREADY_CLOSED",
                message="Cannot escalate an already closed ticket.",
            )

        now = datetime.now(timezone.utc)

        # 1. Sanitize ticket narrative
        original_description = ticket.description
        ticket.description = "[REDACTED BY SAFEGUARDING COMPLIANCE — TRANSFERRED TO AIR-GAPPED UNIT]"
        ticket.status = "closed"
        ticket.updated_at = now

        # 2. Append internal staff note
        internal_msg = TicketMessage(
            id=uuid.uuid4(),
            ticket_id=ticket.id,
            sender_user_id=principal.id,
            message_body="Ticket escalated to Safeguarding Unit. Sensitive narrative redacted under compliance protocol.",
            is_internal_note=True,
            created_at=now,
        )
        db.add(internal_msg)

        # 3. Create air-gapped SafeguardingCase
        case_ref = self.generate_case_reference(db, prefix="SG")
        summary_text = (
            f"Blind escalated from ticket {ticket.ticket_reference}: {escalation_notes}\n\n"
            f"Original Disclosure: {original_description}"
        )
        case = SafeguardingCase(
            id=uuid.uuid4(),
            case_reference=case_ref,
            affected_user_id=ticket.reporter_user_id,
            reporter_user_id=principal.id,
            risk_level=risk_level,
            incident_category=incident_category,
            summary=summary_text,
            status="opened",
            opened_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(case)

        # 4. Insert active statutory safeguarding retention hold
        hold_ref = f"HOLD-SG-{uuid.uuid4().hex[:6].upper()}"
        hold = DataRetentionHold(
            id=uuid.uuid4(),
            hold_reference=hold_ref,
            hold_type="safeguarding_hold",
            target_entity_type="user",
            target_entity_id=ticket.reporter_user_id,
            reason="Statutory safeguarding case active. Record retention mandated under Kenya DPA Section 40(3).",
            placed_by_user_id=principal.id,
            placed_at=now,
            is_active=True,
        )
        db.add(hold)

        # 5. Insert chronological safeguarding events
        event1 = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type="ticket_escalated",
            actor_user_id=principal.id,
            details=f"Blind escalation transferred from support ticket {ticket.ticket_reference}.",
            occurred_at=now,
        )
        db.add(event1)

        if risk_level == "immediate_harm":
            event2 = SafeguardingEvent(
                id=uuid.uuid4(),
                case_id=case.id,
                event_type="crisis_triage",
                actor_user_id=principal.id,
                details="Immediate harm protocol triggered during blind support escalation.",
                occurred_at=now,
            )
            db.add(event2)

        # 6. Immutable administrative action audit log (withholds case reference)
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="support_ticket_blind_escalated",
            target_type="support_ticket",
            target_id=str(ticket.id),
            description=f"Support ticket {ticket.ticket_reference} escalated to safeguarding unit with retention hold placed.",
            metadata_json=json.dumps({
                "ticket_reference": ticket.ticket_reference,
                "risk_level": risk_level,
            }),
            performed_at=now,
        )
        db.add(action)

        db.flush()

        # Sanitized return withholding case_id and case_reference from agent
        return TicketBlindEscalationResponseDTO(
            escalation_successful=True,
            ticket_id=ticket.id,
            ticket_status="closed",
            hold_placed=True,
            message=(
                "Ticket contents sanitized and transferred to Safeguarding Unit. "
                "Local ticket access terminated."
            ),
        )

    # -------------------------------------------------------------------------
    # Feature 25: Immutable Timeline Events & Statutory Reporting
    # -------------------------------------------------------------------------

    def append_event(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingEventCreateRequest,
    ) -> SafeguardingEventDTO:
        """Appends an immutable chronological event to the case timeline."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        now = datetime.now(timezone.utc)
        ev = SafeguardingEvent(
            id=uuid.uuid4(),
            case_id=case.id,
            event_type=request.event_type,
            actor_user_id=principal.id,
            details=request.details,
            occurred_at=now,
        )
        db.add(ev)
        db.flush()

        return SafeguardingEventDTO(
            id=ev.id,
            case_id=ev.case_id,
            event_type=ev.event_type,
            actor_user_id=ev.actor_user_id,
            details=ev.details,
            occurred_at=ev.occurred_at,
        )

    def list_events(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
    ) -> List[SafeguardingEventDTO]:
        """Retrieves immutable chronological timeline ordered strictly by occurred_at ASC."""
        is_lead = principal.has_role("safeguarding_lead")
        is_officer = principal.has_role("safeguarding_officer")

        if not is_lead and not is_officer:
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Access denied: Air-gapped safeguarding boundary enforced.",
            )

        case = db.get(SafeguardingCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                message=f"Safeguarding case '{case_id}' not found.",
            )

        if not is_lead and is_officer:
            if not self._verify_officer_assignment(db, case_id, principal.id):
                raise NotFoundError(
                    code="ERR_SAFEGUARDING_CASE_NOT_FOUND",
                    message=f"Safeguarding case '{case_id}' not found.",
                )

        events = (
            db.execute(
                select(SafeguardingEvent)
                .where(SafeguardingEvent.case_id == case.id)
                .order_by(SafeguardingEvent.occurred_at.asc())
            )
            .scalars()
            .all()
        )

        return [
            SafeguardingEventDTO(
                id=ev.id,
                case_id=ev.case_id,
                event_type=ev.event_type,
                actor_user_id=ev.actor_user_id,
                details=ev.details,
                occurred_at=ev.occurred_at,
            )
            for ev in events
        ]

    def record_crisis_intervention(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: CrisisInterventionRequest,
    ) -> SafeguardingEventDTO:
        """Documents emergency crisis intervention action in the timeline."""
        return self.append_event(
            db=db,
            principal=principal,
            case_id=case_id,
            request=SafeguardingEventCreateRequest(
                event_type=f"crisis_intervention:{request.intervention_type}",
                details=request.details,
            ),
        )

    def record_statutory_escalation(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: StatutoryEscalationRequest,
    ) -> SafeguardingEventDTO:
        """Records statutory referral to external child protection / law enforcement authorities (Lead only)."""
        if not principal.has_role("safeguarding_lead"):
            raise AuthorizationError(
                code="FORBIDDEN",
                message="Statutory external reporting requires Safeguarding Lead authority.",
            )

        details = (
            f"Statutory referral to {request.agency_name} under mandate '{request.statutory_mandate}'. "
            f"Tracking Ref: {request.incident_report_ref}. Notes: {request.notes}"
        )
        return self.append_event(
            db=db,
            principal=principal,
            case_id=case_id,
            request=SafeguardingEventCreateRequest(
                event_type=f"statutory_report:{request.agency_name.lower().replace(' ', '_')}",
                details=details,
            ),
        )


# Singleton instance
safeguarding_service = SafeguardingService()
