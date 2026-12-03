"""Content Moderation & Platform Governance Domain Service (Milestone M2).

Implements:
- Feature 11: Content Moderation Queues (intake, reference generation, queue filtering)
- Feature 12: Moderation Assignment & Review (concurrency-safe claiming, attributable review actions)
- Feature 13: Non-Destructive Programme Suspension (curriculum hierarchy preservation, zero data erasure)
- Feature 14: Decoupled Professional Practice Suspension (directory delisting while preserving learner account)
- Feature 15: Non-Clinical & Non-Financial Guardrails (APP-01 and APP-02 gate compliance, refund signal emission)
"""
from __future__ import annotations

from decimal import Decimal
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    ConflictError,
    DomainException,
    NotFoundError,
    PsychHubAPIException,
    ValidationError,
)
from backend.app.modules.professionals.eligibility import (
    SUBSCRIPTION_REQUIRED_CODE,
    get_eligible_subscription,
    has_valid_authorization,
    require_eligible_therapist,
)
from backend.app.modules.administration.schemas import (
    ModerationActionCreateRequest,
    ModerationActionDTO,
    ModerationCaseClaimResponseDTO,
    ModerationCaseCreateRequest,
    ModerationCaseDetailDTO,
    ModerationCaseDTO,
    ProfessionalPracticeStatusResponseDTO,
    ProgrammeModerationResponseDTO,
    ProgrammeReinstatementRequest,
    ProgrammeSuspensionRequest,
    ProgrammeTakedownRequest,
    ProgrammeTakedownResponseDTO,
    RefundRecommendedSignal,
)
from psychhub_db.models.administration import (
    AdministrativeAction,
    ModerationAction,
    ModerationCase,
)
from psychhub_db.models.identity import User
from psychhub_db.models.marketplace import (
    Lesson,
    Module,
    Programme,
    PublicationHistory,
    Resource,
)
from psychhub_db.models.professionals import (
    ProfessionalAuthorization,
    ProfessionalProfile,
    ProfessionalService,
)

logger = logging.getLogger(__name__)


class ModerationService:
    """Domain service for managing content moderation queues, claiming, decisions, takedowns, and practice governance."""

    def _generate_case_reference(self, db: Session) -> str:
        """Generates a collision-resistant unique moderation case reference (e.g. MOD-YYYYMMDD-XXXXXX)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = uuid.uuid4().hex[:6].upper()
            ref = f"MOD-{date_str}-{suffix}"
            exists = db.execute(
                select(ModerationCase.id).where(ModerationCase.case_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        raise PsychHubAPIException(
            status_code=500,
            code="ERR_REF_GEN_FAILED",
            message="Failed to generate unique case reference after maximum attempts.",
        )

    # =========================================================================
    # Feature 11: Content Moderation Queues
    # =========================================================================

    def create_case(
        self,
        db: Session,
        payload: ModerationCaseCreateRequest,
        reporter_id: Optional[UUID] = None,
    ) -> ModerationCaseDTO:
        """Ingests a new content moderation case, validating target content entity existence."""
        # 1. Validate content entity existence across polymorphic types
        if payload.content_type == "programme":
            prog = db.get(Programme, payload.content_id)
            if not prog:
                raise NotFoundError(
                    code="ERR_PROGRAMME_NOT_FOUND",
                    message=f"Programme '{payload.content_id}' not found.",
                )
        elif payload.content_type == "lesson":
            lesson = db.get(Lesson, payload.content_id)
            if not lesson:
                raise NotFoundError(
                    code="ERR_LESSON_NOT_FOUND",
                    message=f"Lesson '{payload.content_id}' not found.",
                )
        elif payload.content_type == "resource":
            res = db.get(Resource, payload.content_id)
            if not res:
                raise NotFoundError(
                    code="ERR_RESOURCE_NOT_FOUND",
                    message=f"Resource '{payload.content_id}' not found.",
                )
        elif payload.content_type == "profile":
            prof = db.get(ProfessionalProfile, payload.content_id)
            if not prof:
                raise NotFoundError(
                    code="ERR_PROFILE_NOT_FOUND",
                    message=f"ProfessionalProfile '{payload.content_id}' not found.",
                )
        else:
            raise ValidationError(
                code="ERR_INVALID_CONTENT_TYPE",
                message=f"Unsupported moderation content type '{payload.content_type}'.",
            )

        # 2. Generate unique case reference and persist case
        ref = self._generate_case_reference(db)
        now = datetime.now(timezone.utc)
        case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=ref,
            content_type=payload.content_type,
            content_id=payload.content_id,
            reason=payload.reason,
            reported_by_user_id=reporter_id or payload.reported_by_user_id,
            status="pending_review",
            created_at=now,
            updated_at=now,
        )
        db.add(case)
        db.flush()

        return ModerationCaseDTO(
            id=case.id,
            case_reference=case.case_reference,
            content_type=case.content_type,
            content_id=case.content_id,
            reason=case.reason,
            reported_by_user_id=case.reported_by_user_id,
            status=case.status,
            actions_count=0,
            current_reviewer_user_id=None,
            created_at=case.created_at,
            updated_at=case.updated_at,
        )

    def list_cases(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        content_type: Optional[str] = None,
        content_id: Optional[UUID] = None,
        search: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> Tuple[List[ModerationCaseDTO], int]:
        """Queries paginated content moderation cases matching filtering criteria."""
        stmt = select(ModerationCase)
        if status:
            stmt = stmt.where(ModerationCase.status == status)
        if content_type:
            stmt = stmt.where(ModerationCase.content_type == content_type)
        if content_id:
            stmt = stmt.where(ModerationCase.content_id == content_id)
        if search:
            s = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    ModerationCase.case_reference.ilike(s),
                    ModerationCase.reason.ilike(s),
                )
            )
        if from_date:
            stmt = stmt.where(ModerationCase.created_at >= from_date)
        if to_date:
            stmt = stmt.where(ModerationCase.created_at <= to_date)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        cases = (
            db.execute(
                stmt.order_by(ModerationCase.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )

        items: List[ModerationCaseDTO] = []
        for c in cases:
            actions_cnt = len(c.actions) if c.actions else 0
            reviewer_id = c.actions[-1].moderator_user_id if c.actions else None
            items.append(
                ModerationCaseDTO(
                    id=c.id,
                    case_reference=c.case_reference,
                    content_type=c.content_type,
                    content_id=c.content_id,
                    reason=c.reason,
                    reported_by_user_id=c.reported_by_user_id,
                    status=c.status,
                    actions_count=actions_cnt,
                    current_reviewer_user_id=reviewer_id,
                    created_at=c.created_at,
                    updated_at=c.updated_at,
                )
            )
        return items, total

    def get_case_detail(self, db: Session, case_id: UUID) -> ModerationCaseDetailDTO:
        """Retrieves complete moderation case detail with resolved content snapshot and history."""
        case = db.get(ModerationCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_CASE_NOT_FOUND",
                message=f"Moderation case '{case_id}' not found.",
            )

        # Resolve content metadata preview
        content_preview: Dict[str, Any] = {}
        if case.content_type == "programme":
            prog = db.get(Programme, case.content_id)
            if prog:
                content_preview = {
                    "title": prog.title,
                    "slug": prog.slug,
                    "publication_status": prog.publication_status,
                    "modules_count": len(prog.modules) if prog.modules else 0,
                    "creator_profile_id": str(prog.creator_profile_id),
                }
        elif case.content_type == "lesson":
            lesson = db.get(Lesson, case.content_id)
            if lesson:
                content_preview = {
                    "title": lesson.title,
                    "slug": lesson.slug,
                    "module_id": str(lesson.module_id),
                    "display_order": lesson.display_order,
                }
        elif case.content_type == "resource":
            res = db.get(Resource, case.content_id)
            if res:
                content_preview = {
                    "title": res.title,
                    "resource_type": res.resource_type,
                    "storage_ref": res.storage_ref,
                }
        elif case.content_type == "profile":
            prof = db.get(ProfessionalProfile, case.content_id)
            if prof:
                content_preview = {
                    "professional_title": prof.professional_title,
                    "headline": prof.headline,
                    "is_published": prof.is_published,
                    "user_id": str(prof.user_id),
                }

        # Query actions ordered chronologically
        actions = (
            db.execute(
                select(ModerationAction)
                .where(ModerationAction.case_id == case.id)
                .order_by(ModerationAction.performed_at.asc())
            )
            .scalars()
            .all()
        )

        action_dtos = [ModerationActionDTO.model_validate(a) for a in actions]
        reviewer_id = actions[-1].moderator_user_id if actions else None

        return ModerationCaseDetailDTO(
            id=case.id,
            case_reference=case.case_reference,
            content_type=case.content_type,
            content_id=case.content_id,
            reason=case.reason,
            reported_by_user_id=case.reported_by_user_id,
            status=case.status,
            current_reviewer_user_id=reviewer_id,
            content_metadata=content_preview,
            actions=action_dtos,
            created_at=case.created_at,
            updated_at=case.updated_at,
        )

    # =========================================================================
    # Feature 12: Moderation Assignment & Review
    # =========================================================================

    def claim_case(
        self,
        db: Session,
        case_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> ModerationCaseClaimResponseDTO:
        """Claims a moderation case for review using row-level locking to prevent race conditions."""
        # Row-level lock to prevent concurrent claim races
        case = db.execute(
            select(ModerationCase).where(ModerationCase.id == case_id).with_for_update()
        ).scalar_one_or_none()
        if not case:
            raise NotFoundError(
                code="ERR_CASE_NOT_FOUND",
                message=f"Moderation case '{case_id}' not found.",
            )

        if case.status in ("approved", "rejected", "removed"):
            raise ConflictError(
                code="ERR_CASE_CLOSED",
                message=f"Cannot claim closed moderation case in status '{case.status}'.",
            )

        if case.status == "under_review":
            raise ConflictError(
                code="ERR_CASE_ALREADY_CLAIMED",
                message=f"Moderation case '{case.case_reference}' is already under review by another moderator.",
            )

        prev_status = case.status
        now = datetime.now(timezone.utc)
        case.status = "under_review"
        case.updated_at = now

        # Record administrative claim audit log
        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="claim_moderation_case",
            target_type="moderation_case",
            target_id=str(case.id),
            description=f"Moderator {principal.email} claimed moderation case {case.case_reference}.",
            metadata_json=json.dumps({
                "moderator_user_id": str(principal.id),
                "case_reference": case.case_reference,
                "claimed_at": now.isoformat(),
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ModerationCaseClaimResponseDTO(
            case_id=case.id,
            case_reference=case.case_reference,
            previous_status=prev_status,
            current_status=case.status,
            claimed_by_user_id=principal.id,
            claimed_at=now,
            message=f"Moderation case {case.case_reference} successfully claimed for review.",
        )

    def execute_action(
        self,
        db: Session,
        case_id: UUID,
        payload: ModerationActionCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> ModerationActionDTO:
        """Executes attributable review decision (approve, reject, unpublish, warn, escalate)."""
        case = db.execute(
            select(ModerationCase).where(ModerationCase.id == case_id).with_for_update()
        ).scalar_one_or_none()
        if not case:
            raise NotFoundError(
                code="ERR_CASE_NOT_FOUND",
                message=f"Moderation case '{case_id}' not found.",
            )

        now = datetime.now(timezone.utc)

        # 1. Insert immutable review action
        action = ModerationAction(
            id=uuid.uuid4(),
            case_id=case.id,
            moderator_user_id=principal.id,
            action_type=payload.action_type,
            reason=payload.reason,
            performed_at=now,
        )
        db.add(action)

        # 2. State machine transitions
        if payload.action_type == "approve":
            case.status = "approved"
            # If programme was previously suspended, reinstate to published
            if case.content_type == "programme":
                prog = db.get(Programme, case.content_id)
                if prog and prog.publication_status == "suspended":
                    require_eligible_therapist(
                        db,
                        professional_profile_id=prog.creator_profile_id,
                        accept_active_auth_alias=True,
                        for_share=True,
                        action_description="reinstate programme publication",
                    )
                    old_status = prog.publication_status
                    prog.publication_status = "published"
                    prog.updated_at = now
                    pub_hist = PublicationHistory(
                        id=uuid.uuid4(),
                        programme_id=prog.id,
                        old_status=old_status,
                        new_status="published",
                        reason=f"[MODERATION:APPROVE] {payload.reason}",
                        changed_by_user_id=principal.id,
                        changed_at=now,
                    )
                    db.add(pub_hist)
            elif case.content_type == "profile":
                prof = db.get(ProfessionalProfile, case.content_id)
                if prof:
                    auth = db.execute(
                        select(ProfessionalAuthorization).where(
                            ProfessionalAuthorization.professional_profile_id == prof.id
                        )
                    ).scalar_one_or_none()
                    if auth and auth.authorization_status == "suspended":
                        auth.authorization_status = "authorized"
                    if not prof.is_published:
                        prof_user = db.get(User, prof.user_id)
                        active_services_count = (
                            db.execute(
                                select(func.count(ProfessionalService.id)).where(
                                    ProfessionalService.professional_profile_id == prof.id,
                                    ProfessionalService.is_active.is_(True),
                                )
                            ).scalar()
                            or 0
                        )
                        if (
                            prof_user is not None
                            and prof_user.account_status == "active"
                            and has_valid_authorization(auth, now=now)
                            and get_eligible_subscription(db, prof.id, now=now) is not None
                            and active_services_count >= 1
                        ):
                            prof.is_published = True

        elif payload.action_type == "reject":
            case.status = "rejected"

        elif payload.action_type == "unpublish":
            case.status = "removed"
            # Non-destructive unpublishing
            if case.content_type == "programme":
                prog = db.get(Programme, case.content_id)
                if prog:
                    old_status = prog.publication_status
                    prog.publication_status = "suspended"
                    prog.updated_at = now
                    pub_hist = PublicationHistory(
                        id=uuid.uuid4(),
                        programme_id=prog.id,
                        old_status=old_status,
                        new_status="suspended",
                        reason=f"[MODERATION:UNPUBLISH] {payload.reason}",
                        changed_by_user_id=principal.id,
                        changed_at=now,
                    )
                    db.add(pub_hist)
            elif case.content_type == "profile":
                prof = db.get(ProfessionalProfile, case.content_id)
                if prof:
                    prof.is_published = False
                    auth = db.execute(
                        select(ProfessionalAuthorization).where(
                            ProfessionalAuthorization.professional_profile_id == prof.id
                        )
                    ).scalar_one_or_none()
                    if auth:
                        auth.authorization_status = "suspended"
                    # Strictly preserve users.account_status = 'active'!

        elif payload.action_type == "warn":
            # Per Doc 04 §2.3: creator warned, content remains published
            case.status = "approved"

        elif payload.action_type == "escalate":
            case.status = "under_review"

        case.updated_at = now

        # 3. Log administrative audit action
        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type=f"moderation_{payload.action_type}",
            target_type="moderation_case",
            target_id=str(case.id),
            description=f"Moderation action '{payload.action_type}' recorded on case {case.case_reference}: {payload.reason}",
            metadata_json=json.dumps({
                "action_type": payload.action_type,
                "content_type": case.content_type,
                "content_id": str(case.content_id),
                "curriculum_remediation_required": payload.curriculum_remediation_required,
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ModerationActionDTO.model_validate(action)

    def get_case_history(self, db: Session, case_id: UUID) -> List[ModerationActionDTO]:
        """Retrieves chronological review action history for a specific case."""
        case = db.get(ModerationCase, case_id)
        if not case:
            raise NotFoundError(
                code="ERR_CASE_NOT_FOUND",
                message=f"Moderation case '{case_id}' not found.",
            )

        actions = (
            db.execute(
                select(ModerationAction)
                .where(ModerationAction.case_id == case.id)
                .order_by(ModerationAction.performed_at.asc())
            )
            .scalars()
            .all()
        )
        return [ModerationActionDTO.model_validate(a) for a in actions]

    def list_actions(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        moderator_user_id: Optional[UUID] = None,
        action_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> Tuple[List[ModerationActionDTO], int]:
        """Lists system-wide moderation review actions for auditing."""
        stmt = select(ModerationAction)
        if moderator_user_id:
            stmt = stmt.where(ModerationAction.moderator_user_id == moderator_user_id)
        if action_type:
            stmt = stmt.where(ModerationAction.action_type == action_type)
        if from_date:
            stmt = stmt.where(ModerationAction.performed_at >= from_date)
        if to_date:
            stmt = stmt.where(ModerationAction.performed_at <= to_date)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        actions = (
            db.execute(
                stmt.order_by(ModerationAction.performed_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )

        return [ModerationActionDTO.model_validate(a) for a in actions], total

    # =========================================================================
    # Feature 13: Non-Destructive Programme Suspension
    # =========================================================================

    def suspend_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeSuspensionRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeModerationResponseDTO:
        """Non-destructively suspends a programme, strictly preserving all child modules and lessons."""
        programme = db.execute(
            select(Programme).where(Programme.id == programme_id).with_for_update()
        ).scalar_one_or_none()
        if not programme:
            raise NotFoundError(
                code="ERR_PROGRAMME_NOT_FOUND",
                message=f"Programme '{programme_id}' not found.",
            )

        if programme.publication_status == "suspended":
            raise ConflictError(
                code="ERR_PROGRAMME_ALREADY_SUSPENDED",
                message=f"Programme '{programme.title}' is already suspended under moderation freeze.",
            )

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)

        # Snapshot child hierarchy to guarantee zero data erasure
        modules_count = len(programme.modules) if programme.modules else 0
        lessons_count = sum(len(m.lessons) for m in programme.modules) if programme.modules else 0

        # Mutate publication status to 'suspended'
        programme.publication_status = "suspended"
        programme.updated_at = now

        # Record publication history transition
        pub_hist = PublicationHistory(
            id=uuid.uuid4(),
            programme_id=programme.id,
            old_status=old_status,
            new_status="suspended",
            reason=f"[MODERATION:SUSPEND] {payload.reason}",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_hist)

        # Update linked ModerationCase and insert ModerationAction if case_id provided
        if payload.case_id:
            mod_case = db.get(ModerationCase, payload.case_id)
            if mod_case:
                mod_case.status = "removed"
                mod_case.updated_at = now
                action = ModerationAction(
                    id=uuid.uuid4(),
                    case_id=mod_case.id,
                    moderator_user_id=principal.id,
                    action_type="unpublish",
                    reason=payload.reason,
                    performed_at=now,
                )
                db.add(action)

        # Record immutable administrative action audit log
        admin_action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="programme_suspension",
            target_type="programme",
            target_id=str(programme.id),
            description=payload.reason,
            metadata_json=json.dumps({
                "programme_slug": programme.slug,
                "previous_status": old_status,
                "new_status": "suspended",
                "modules_count": modules_count,
                "lessons_count": lessons_count,
                "reason_category": payload.reason_category,
                "case_id": str(payload.case_id) if payload.case_id else None,
            }),
            performed_at=now,
        )
        db.add(admin_action)
        db.flush()

        return ProgrammeModerationResponseDTO(
            programme_id=programme.id,
            slug=programme.slug,
            previous_status=old_status,
            current_status="suspended",
            hierarchy_preserved=True,
            modules_count=modules_count,
            lessons_count=lessons_count,
            action_timestamp=now,
            moderator_user_id=principal.id,
            case_id=payload.case_id,
            administrative_action_id=admin_action.id,
            message="Programme successfully suspended; curriculum hierarchy completely preserved.",
        )

    def reinstate_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeReinstatementRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeModerationResponseDTO:
        """Reinstates a suspended programme back to published status."""
        programme = db.execute(
            select(Programme).where(Programme.id == programme_id).with_for_update()
        ).scalar_one_or_none()
        if not programme:
            raise NotFoundError(
                code="ERR_PROGRAMME_NOT_FOUND",
                message=f"Programme '{programme_id}' not found.",
            )

        if programme.publication_status != "suspended":
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_INVALID_STATUS_TRANSITION",
                message=f"Only suspended programmes can be reinstated. Current status is '{programme.publication_status}'.",
            )

        require_eligible_therapist(
            db,
            professional_profile_id=programme.creator_profile_id,
            accept_active_auth_alias=True,
            for_share=True,
            action_description="reinstate programme publication",
        )

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)
        modules_count = len(programme.modules) if programme.modules else 0
        lessons_count = sum(len(m.lessons) for m in programme.modules) if programme.modules else 0

        programme.publication_status = "published"
        programme.updated_at = now

        pub_hist = PublicationHistory(
            id=uuid.uuid4(),
            programme_id=programme.id,
            old_status="suspended",
            new_status="published",
            reason=f"[MODERATION:REINSTATE] {payload.reason}",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_hist)

        if payload.case_id:
            mod_case = db.get(ModerationCase, payload.case_id)
            if mod_case:
                mod_case.status = "approved"
                mod_case.updated_at = now
                action = ModerationAction(
                    id=uuid.uuid4(),
                    case_id=mod_case.id,
                    moderator_user_id=principal.id,
                    action_type="approve",
                    reason=payload.reason,
                    performed_at=now,
                )
                db.add(action)

        admin_action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="programme_reinstatement",
            target_type="programme",
            target_id=str(programme.id),
            description=payload.reason,
            metadata_json=json.dumps({
                "programme_slug": programme.slug,
                "previous_status": old_status,
                "new_status": "published",
                "modules_count": modules_count,
                "lessons_count": lessons_count,
                "case_id": str(payload.case_id) if payload.case_id else None,
            }),
            performed_at=now,
        )
        db.add(admin_action)
        db.flush()

        return ProgrammeModerationResponseDTO(
            programme_id=programme.id,
            slug=programme.slug,
            previous_status="suspended",
            current_status="published",
            hierarchy_preserved=True,
            modules_count=modules_count,
            lessons_count=lessons_count,
            action_timestamp=now,
            moderator_user_id=principal.id,
            case_id=payload.case_id,
            administrative_action_id=admin_action.id,
            message="Programme successfully reinstated to general catalog.",
        )

    def takedown_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeTakedownRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeTakedownResponseDTO:
        """Executes canonical programme takedown alias (Doc 12 §3.2) preserving curriculum hierarchy."""
        programme = db.execute(
            select(Programme).where(Programme.id == programme_id).with_for_update()
        ).scalar_one_or_none()
        if not programme:
            raise NotFoundError(
                code="ERR_PROGRAMME_NOT_FOUND",
                message=f"Programme '{programme_id}' not found.",
            )

        prev_status = programme.publication_status
        now = datetime.now(timezone.utc)
        programme.publication_status = "suspended"
        programme.updated_at = now

        ref = self._generate_case_reference(db)
        case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=ref,
            content_type="programme",
            content_id=programme.id,
            reason=f"[{payload.reason_category}] {payload.moderator_notes}",
            reported_by_user_id=principal.id,
            status="removed",
            created_at=now,
            updated_at=now,
        )
        db.add(case)
        db.flush()

        action = ModerationAction(
            id=uuid.uuid4(),
            case_id=case.id,
            moderator_user_id=principal.id,
            action_type="unpublish",
            reason=payload.moderator_notes,
            performed_at=now,
        )
        db.add(action)

        pub_hist = PublicationHistory(
            id=uuid.uuid4(),
            programme_id=programme.id,
            old_status=prev_status,
            new_status="suspended",
            reason=f"[MODERATION:TAKEDOWN] {payload.moderator_notes}",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_hist)

        modules_cnt = len(programme.modules) if programme.modules else 0
        lessons_cnt = sum(len(m.lessons) for m in programme.modules) if programme.modules else 0

        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="programme_takedown",
            target_type="programme",
            target_id=str(programme.id),
            description=f"Programme takedown executed: {payload.moderator_notes}",
            metadata_json=json.dumps({
                "reason_category": payload.reason_category,
                "modules_preserved": modules_cnt,
                "lessons_preserved": lessons_cnt,
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ProgrammeTakedownResponseDTO(
            programme_id=programme.id,
            previous_status=prev_status,
            current_status=programme.publication_status,
            hierarchy_preserved=True,
            modules_count=modules_cnt,
            lessons_count=lessons_cnt,
            takedown_timestamp=now,
        )

    # =========================================================================
    # Feature 14: Decoupled Professional Practice Suspension
    # =========================================================================

    def suspend_professional_practice(
        self,
        db: Session,
        profile_id: UUID,
        admin_user_id: UUID,
        reason: str,
        disciplinary_reference: Optional[str] = None,
    ) -> Tuple[ProfessionalProfile, Optional[ProfessionalAuthorization]]:
        """Suspends professional practice authorization and unpublishes directory listing.

        INVARIANT (Feature 14 & TC-MOD-01):
        users.account_status strictly remains 'active'.
        Learner enrolments and personal therapy client bookings remain completely intact.
        """
        profile = db.get(ProfessionalProfile, profile_id)
        if not profile:
            raise NotFoundError(
                code="ERR_PROFILE_NOT_FOUND",
                message=f"ProfessionalProfile '{profile_id}' not found.",
            )

        user = db.get(User, profile.user_id)
        if not user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"User '{profile.user_id}' not found.",
            )

        now = datetime.now(timezone.utc)

        # 1. Targeted Practice Suspension
        profile.is_published = False

        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile_id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if auth:
            auth.authorization_status = "suspended"

        # 2. Strict Decoupling Invariant Check
        # User account status MUST remain 'active' (never deactivated or suspended)
        if user.account_status != "active":
            logger.warning(
                "Practitioner user account status was '%s' prior to suspension. Preserving state without deactivation.",
                user.account_status,
            )
        # We explicitly do NOT touch user.account_status or revoke user auth sessions!

        # 3. Log Immutable Administrative Action
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user_id,
            action_type="professional_practice_suspended",
            target_type="professional_profile",
            target_id=str(profile.id),
            description=reason,
            metadata_json=json.dumps({
                "user_id": str(user.id),
                "disciplinary_reference": disciplinary_reference,
                "authorization_id": str(auth.id) if auth else None,
                "user_account_status": user.account_status,
            }),
            performed_at=now,
        )
        db.add(action)
        db.flush()

        return profile, auth

    def reinstate_professional_practice(
        self,
        db: Session,
        profile_id: UUID,
        admin_user_id: UUID,
        reason: str,
        clearance_reference: Optional[str] = None,
    ) -> Tuple[ProfessionalProfile, Optional[ProfessionalAuthorization]]:
        """Reinstates professional practice authorization and restores directory visibility."""
        profile = db.get(ProfessionalProfile, profile_id)
        if not profile:
            raise NotFoundError(
                code="ERR_PROFILE_NOT_FOUND",
                message=f"ProfessionalProfile '{profile_id}' not found.",
            )

        user = db.get(User, profile.user_id)
        if not user:
            raise NotFoundError(
                code="ERR_USER_NOT_FOUND",
                message=f"User '{profile.user_id}' not found.",
            )

        now = datetime.now(timezone.utc)

        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile_id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if auth:
            auth.authorization_status = "authorized"

        has_eligible_sub = get_eligible_subscription(db, profile.id, now=now) is not None
        active_services_count = (
            db.execute(
                select(func.count(ProfessionalService.id)).where(
                    ProfessionalService.professional_profile_id == profile.id,
                    ProfessionalService.is_active.is_(True),
                )
            ).scalar()
            or 0
        )
        if (
            user.account_status == "active"
            and has_eligible_sub
            and has_valid_authorization(auth, now=now)
            and active_services_count >= 1
        ):
            profile.is_published = True
        else:
            profile.is_published = False

        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user_id,
            action_type="professional_practice_reinstated",
            target_type="professional_profile",
            target_id=str(profile.id),
            description=reason,
            metadata_json=json.dumps({
                "user_id": str(user.id),
                "clearance_reference": clearance_reference,
                "authorization_id": str(auth.id) if auth else None,
                "user_account_status": user.account_status,
            }),
            performed_at=now,
        )
        db.add(action)
        db.flush()

        return profile, auth

    # =========================================================================
    # Feature 15: Non-Clinical & Non-Financial Guardrails
    # =========================================================================

    def emit_refund_recommendation(
        self,
        db: Session,
        admin_user_id: UUID,
        client_user_id: UUID,
        amount: Decimal,
        currency: str,
        reason: str,
        complaint_id: Optional[UUID] = None,
        moderation_case_id: Optional[UUID] = None,
        booking_id: Optional[UUID] = None,
    ) -> RefundRecommendedSignal:
        """Emits a financial refund recommendation signal without directly mutating ledger tables.

        INVARIANT (Feature 15 & APP-02 Gate):
        Zero double-entry ledger mutations in Group F.
        Signal emitted to Group E Payments Engine for authoritative settlement.
        """
        if amount <= Decimal("0"):
            raise ValidationError(
                code="ERR_INVALID_REFUND_AMOUNT",
                message="Refund amount must be strictly greater than zero.",
            )

        now = datetime.now(timezone.utc)
        signal = RefundRecommendedSignal(
            signal_id=uuid.uuid4(),
            source_domain="administration",
            complaint_id=complaint_id,
            moderation_case_id=moderation_case_id,
            booking_id=booking_id,
            client_user_id=client_user_id,
            amount=amount,
            currency=currency.upper(),
            reason=reason,
            recommended_by_user_id=admin_user_id,
            timestamp=now,
        )

        # Log Administrative Action recording signal emission
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user_id,
            action_type="refund_recommended_signal_emitted",
            target_type="user",
            target_id=str(client_user_id),
            description=f"Recommended refund of {currency} {amount}: {reason}",
            metadata_json=json.dumps({
                "signal_id": str(signal.signal_id),
                "amount": str(amount),
                "currency": currency,
                "complaint_id": str(complaint_id) if complaint_id else None,
                "moderation_case_id": str(moderation_case_id) if moderation_case_id else None,
            }),
            performed_at=now,
        )
        db.add(action)
        db.flush()

        return signal


moderation_service = ModerationService()
