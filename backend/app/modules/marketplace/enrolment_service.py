"""Group C Public Discovery, Enrolment, Entitlement & Purchase Fulfilment Service (C05)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.storage import (
    PresignedDownloadRequest,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    ConflictError,
    DomainException,
    PermissionDeniedError,
    ResourceNotFoundError,
    StateTransitionError,
)
from backend.app.modules.marketplace.schemas import (
    CheckoutInitRequest,
    CheckoutInitResponse,
    EnrolmentActionResponse,
    EntitlementCheckResponse,
    PaymentAllocationEventPayload,
    PaymentRefundEventPayload,
    PreviewLessonDetailDTO,
    PublicCreatorSummaryDTO,
    PublicProgrammeDetailDTO,
    PublicProgrammeSummaryDTO,
    PublicSyllabusLessonDTO,
    PublicSyllabusModuleDTO,
)
from backend.app.modules.professionals.eligibility import (
    active_subscription_exists_clause,
    require_eligible_therapist,
)
from psychhub_db.models.identity import User
from psychhub_db.models.learning import (
    LessonProgress,
    ModuleProgress,
    ProgrammeProgress,
)
from psychhub_db.models.marketplace import Enrolment, Lesson, Module, Programme
from psychhub_db.models.payments import FinancialObligation, Payment, PaymentAllocation, Refund
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile


def resolve_programme_by_slug_or_id(db: Session, slug_or_id: str) -> Programme:
    """Resolves a Programme by either UUID string or slug."""
    programme: Optional[Programme] = None
    try:
        parsed_uuid = UUID(str(slug_or_id))
        programme = db.get(Programme, parsed_uuid)
    except (ValueError, TypeError):
        programme = None

    if not programme:
        programme = db.execute(
            select(Programme).where(Programme.slug == str(slug_or_id).strip().lower())
        ).scalar_one_or_none()

    if not programme:
        raise ResourceNotFoundError("Programme", str(slug_or_id))

    return programme


class MarketplaceEnrolmentService:
    """Service enforcing C05 discovery, entitlement, enrolment, and Group E payment fulfilment."""

    # =========================================================================
    # PUBLIC CATALOGUE & DISCOVERY
    # =========================================================================

    @staticmethod
    def list_public_programmes(
        db: Session,
        query: Optional[str] = None,
        pricing_type: Optional[str] = None,
        difficulty_level: Optional[str] = None,
        min_price: Optional[Decimal] = None,
        max_price: Optional[Decimal] = None,
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[PublicProgrammeSummaryDTO], int]:
        """
        Lists published programmes whose creator has an active account and active authorization.
        Draft, archived, and suspended programmes are strictly excluded.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(Programme, ProfessionalProfile)
            .join(ProfessionalProfile, ProfessionalProfile.id == Programme.creator_profile_id)
            .join(User, User.id == ProfessionalProfile.user_id)
            .join(
                ProfessionalAuthorization,
                ProfessionalAuthorization.professional_profile_id == ProfessionalProfile.id,
            )
            .where(
                Programme.publication_status == "published",
                User.account_status == "active",
                ProfessionalAuthorization.authorization_status.in_(["authorized", "active"]),
                or_(
                    ProfessionalAuthorization.expires_at.is_(None),
                    ProfessionalAuthorization.expires_at > now,
                ),
                active_subscription_exists_clause(ProfessionalProfile.id, now),
            )
        )

        if query and query.strip():
            q = f"%{query.strip()}%"
            stmt = stmt.where(
                or_(
                    Programme.title.ilike(q),
                    Programme.summary.ilike(q),
                    Programme.description.ilike(q),
                )
            )
        if pricing_type:
            stmt = stmt.where(Programme.pricing_type == pricing_type.strip().lower())
        if difficulty_level:
            stmt = stmt.where(Programme.difficulty_level == difficulty_level.strip().lower())
        if min_price is not None:
            stmt = stmt.where(Programme.price >= min_price)
        if max_price is not None:
            stmt = stmt.where(Programme.price <= max_price)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = db.execute(count_stmt).scalar() or 0

        rows = db.execute(
            stmt.order_by(Programme.published_at.desc().nullslast(), Programme.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        ).all()

        items: List[PublicProgrammeSummaryDTO] = []
        for prog, prof in rows:
            mod_count = db.execute(
                select(func.count(Module.id)).where(
                    Module.programme_id == prog.id,
                    Module.is_published.is_(True),
                )
            ).scalar() or 0
            les_count = db.execute(
                select(func.count(Lesson.id))
                .join(Module, Module.id == Lesson.module_id)
                .where(
                    Module.programme_id == prog.id,
                    Module.is_published.is_(True),
                    Lesson.is_published.is_(True),
                )
            ).scalar() or 0

            items.append(
                PublicProgrammeSummaryDTO(
                    id=prog.id,
                    slug=prog.slug,
                    title=prog.title,
                    summary=prog.summary,
                    pricing_type=prog.pricing_type,
                    price=prog.price,
                    currency=prog.currency,
                    difficulty_level=prog.difficulty_level,
                    publication_status=prog.publication_status,
                    published_at=prog.published_at,
                    modules_count=mod_count,
                    lessons_count=les_count,
                    creator=PublicCreatorSummaryDTO(
                        profile_id=prof.id,
                        professional_title=prof.professional_title,
                        headline=prof.headline,
                    ),
                )
            )

        return items, total

    @staticmethod
    def get_public_programme_detail(
        db: Session,
        slug_or_id: str,
    ) -> PublicProgrammeDetailDTO:
        """
        Returns public programme detail and syllabus outline.
        Strictly masks body_content and media_storage_ref on all lessons.
        Rejects draft, archived, or suspended programmes with 404.
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)
        if programme.publication_status != "published":
            raise ResourceNotFoundError("Programme", slug_or_id)

        profile = db.get(ProfessionalProfile, programme.creator_profile_id)
        if not profile:
            raise ResourceNotFoundError("Programme", slug_or_id)
        try:
            require_eligible_therapist(
                db,
                professional_profile_id=profile.id,
                accept_active_auth_alias=True,
                for_share=True,
                action_description="display public programme details",
            )
        except DomainException:
            raise ResourceNotFoundError("Programme", slug_or_id)

        modules = list(
            db.execute(
                select(Module)
                .where(
                    Module.programme_id == programme.id,
                    Module.is_published.is_(True),
                )
                .order_by(Module.display_order.asc())
            ).scalars().all()
        )

        module_dtos: List[PublicSyllabusModuleDTO] = []
        for mod in modules:
            lessons = list(
                db.execute(
                    select(Lesson)
                    .where(
                        Lesson.module_id == mod.id,
                        Lesson.is_published.is_(True),
                    )
                    .order_by(Lesson.display_order.asc())
                ).scalars().all()
            )
            lesson_dtos = [
                PublicSyllabusLessonDTO(
                    id=les.id,
                    slug=les.slug,
                    title=les.title,
                    content_type=les.content_type,
                    duration_seconds=les.duration_seconds,
                    display_order=les.display_order,
                    is_preview=les.is_preview,
                )
                for les in lessons
            ]
            module_dtos.append(
                PublicSyllabusModuleDTO(
                    id=mod.id,
                    title=mod.title,
                    description=mod.description,
                    display_order=mod.display_order,
                    lessons=lesson_dtos,
                )
            )

        return PublicProgrammeDetailDTO(
            id=programme.id,
            slug=programme.slug,
            title=programme.title,
            summary=programme.summary,
            description=programme.description,
            pricing_type=programme.pricing_type,
            price=programme.price,
            currency=programme.currency,
            difficulty_level=programme.difficulty_level,
            publication_status=programme.publication_status,
            published_at=programme.published_at,
            creator=PublicCreatorSummaryDTO(
                profile_id=profile.id,
                professional_title=profile.professional_title,
                headline=profile.headline,
            ),
            modules=module_dtos,
        )

    @staticmethod
    async def get_public_preview_lesson(
        db: Session,
        storage: StorageProviderProtocol,
        slug_or_id: str,
        lesson_slug: str,
        requester_user_id: Optional[UUID] = None,
    ) -> PreviewLessonDetailDTO:
        """
        Serves free preview lesson content ONLY when programme is published,
        module is published, lesson is published, and lesson.is_preview is True.
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)
        if programme.publication_status != "published":
            raise ResourceNotFoundError("Programme", slug_or_id)
        try:
            require_eligible_therapist(
                db,
                professional_profile_id=programme.creator_profile_id,
                accept_active_auth_alias=True,
                for_share=True,
                action_description="display public preview lesson",
            )
        except DomainException:
            raise ResourceNotFoundError("Programme", slug_or_id)

        row = db.execute(
            select(Lesson, Module)
            .join(Module, Module.id == Lesson.module_id)
            .where(
                Module.programme_id == programme.id,
                Module.is_published.is_(True),
                Lesson.slug == lesson_slug.strip().lower(),
                Lesson.is_published.is_(True),
            )
        ).first()

        if not row:
            raise ResourceNotFoundError("Lesson", lesson_slug)

        lesson, module = row
        if not lesson.is_preview:
            raise PermissionDeniedError(
                "This lesson is not marked as a free preview. Active programme enrolment is required."
            )

        stream_url: Optional[str] = None
        if lesson.media_storage_ref:
            dl = await storage.generate_presigned_download(
                PresignedDownloadRequest(
                    storage_ref=lesson.media_storage_ref,
                    requester_user_id=requester_user_id or UUID(int=0),
                    purpose_reason="public_lesson_preview",
                )
            )
            stream_url = dl.download_url

        return PreviewLessonDetailDTO(
            id=lesson.id,
            module_id=module.id,
            programme_slug=programme.slug,
            slug=lesson.slug,
            title=lesson.title,
            content_type=lesson.content_type,
            body_content=lesson.body_content,
            media_stream_url=stream_url,
            duration_seconds=lesson.duration_seconds,
            is_preview=True,
        )

    # =========================================================================
    # ENTITLEMENT VERIFICATION (DEFAULT-DENY)
    # =========================================================================

    @staticmethod
    def check_programme_entitlement(
        db: Session,
        principal: Optional[AuthenticatedPrincipal],
        slug_or_id: str,
    ) -> EntitlementCheckResponse:
        """
        Evaluates whether caller has entitlement to access protected programme content.
        Default-deny:
        - Unauthenticated -> False
        - Pending payment / cancelled / revoked enrolment -> False
        - Active or completed enrolment -> True (even if programme was later archived/suspended)
        - Programme creator or platform admin -> True
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)

        if not principal:
            return EntitlementCheckResponse(
                has_access=False,
                is_entitled=False,
                reason="unauthenticated",
                enrolment_id=None,
                enrolment_status=None,
            )

        # Check creator ownership
        profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
        ).scalar_one_or_none()
        if profile and programme.creator_profile_id == profile.id:
            return EntitlementCheckResponse(
                has_access=True,
                is_entitled=True,
                reason="creator_ownership",
                enrolment_id=None,
                enrolment_status="creator",
            )

        # Check admin override
        if principal.has_role("platform_admin") or principal.has_role("super_admin"):
            return EntitlementCheckResponse(
                has_access=True,
                is_entitled=True,
                reason="admin_override",
                enrolment_id=None,
                enrolment_status="admin",
            )

        # Lookup learner enrolments ordered by active/completed priority
        enrolments = list(
            db.execute(
                select(Enrolment)
                .where(
                    Enrolment.user_id == principal.id,
                    Enrolment.programme_id == programme.id,
                )
                .order_by(Enrolment.enrolled_at.desc())
            ).scalars().all()
        )

        if not enrolments:
            return EntitlementCheckResponse(
                has_access=False,
                is_entitled=False,
                reason="not_enrolled",
                enrolment_id=None,
                enrolment_status=None,
            )

        for enr in enrolments:
            if enr.status in ("active", "completed"):
                return EntitlementCheckResponse(
                    has_access=True,
                    is_entitled=True,
                    reason=f"enrolment_{enr.status}",
                    enrolment_id=enr.id,
                    enrolment_status=enr.status,
                )

        latest = enrolments[0]
        return EntitlementCheckResponse(
            has_access=False,
            is_entitled=False,
            reason=f"enrolment_{latest.status}",
            enrolment_id=latest.id,
            enrolment_status=latest.status,
        )

    # =========================================================================
    # PROGRESS INITIALIZATION HELPER
    # =========================================================================

    @staticmethod
    def ensure_progress_hierarchy_initialized(
        db: Session,
        enrolment: Enrolment,
        programme_id: UUID,
    ) -> ProgrammeProgress:
        """
        Idempotently initializes or updates ProgrammeProgress and ModuleProgress
        rows for an active enrolment.
        """
        published_modules = list(
            db.execute(
                select(Module)
                .where(
                    Module.programme_id == programme_id,
                    Module.is_published.is_(True),
                )
                .order_by(Module.display_order.asc())
            ).scalars().all()
        )

        total_programme_lessons = 0
        for mod in published_modules:
            mod_lesson_count = db.execute(
                select(func.count(Lesson.id)).where(
                    Lesson.module_id == mod.id,
                    Lesson.is_published.is_(True),
                )
            ).scalar() or 0
            total_programme_lessons += mod_lesson_count

            mod_prog = db.execute(
                select(ModuleProgress).where(
                    ModuleProgress.enrolment_id == enrolment.id,
                    ModuleProgress.module_id == mod.id,
                )
            ).scalar_one_or_none()

            if not mod_prog:
                db.add(
                    ModuleProgress(
                        enrolment_id=enrolment.id,
                        module_id=mod.id,
                        completed_lessons_count=0,
                        total_lessons_count=mod_lesson_count,
                        is_completed=False,
                        completed_at=None,
                    )
                )
            else:
                mod_prog.total_lessons_count = mod_lesson_count

        prog_progress = db.execute(
            select(ProgrammeProgress).where(ProgrammeProgress.enrolment_id == enrolment.id)
        ).scalar_one_or_none()

        now = datetime.now(timezone.utc)
        if not prog_progress:
            prog_progress = ProgrammeProgress(
                enrolment_id=enrolment.id,
                completed_lessons_count=0,
                total_lessons_count=total_programme_lessons,
                progress_percentage=Decimal("0.00"),
                is_completed=False,
                last_accessed_at=now,
                completed_at=None,
            )
            db.add(prog_progress)
            db.flush()
        else:
            prog_progress.total_lessons_count = total_programme_lessons
            if total_programme_lessons > 0:
                pct = (
                    Decimal(prog_progress.completed_lessons_count)
                    / Decimal(total_programme_lessons)
                    * Decimal("100.00")
                ).quantize(Decimal("0.01"))
                prog_progress.progress_percentage = min(pct, Decimal("100.00"))
            db.flush()

        return prog_progress

    # =========================================================================
    # FREE ENROLMENT & PAID CHECKOUT INITIATION
    # =========================================================================

    @staticmethod
    def enroll_in_free_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
    ) -> Tuple[EnrolmentActionResponse, bool]:
        """
        Enrolls an authenticated user in a published FREE programme.
        Uses row-level locking on the User row to prevent race-condition duplicates (UDR-C-02).
        Returns (EnrolmentActionResponse, created_new_bool).
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)

        if programme.publication_status != "published":
            raise StateTransitionError(
                f"Cannot enrol in a programme with status '{programme.publication_status}'."
            )

        if programme.pricing_type != "free" or programme.price > Decimal("0.00"):
            raise DomainException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                code="PAID_PROGRAMME_REQUIRES_CHECKOUT",
                message="Paid programmes require payment fulfilment via checkout before access is granted.",
            )

        require_eligible_therapist(
            db,
            professional_profile_id=programme.creator_profile_id,
            accept_active_auth_alias=True,
            for_share=True,
            action_description="accept programme enrolments",
        )

        # Lock User row to serialize concurrent enrolment requests for this user
        db.execute(select(User).where(User.id == principal.id).with_for_update()).scalar_one()

        existing_enrolments = list(
            db.execute(
                select(Enrolment)
                .where(
                    Enrolment.user_id == principal.id,
                    Enrolment.programme_id == programme.id,
                )
                .with_for_update()
                .order_by(Enrolment.enrolled_at.desc())
            ).scalars().all()
        )

        for enr in existing_enrolments:
            if enr.status in ("active", "completed"):
                prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
                    db, enr, programme.id
                )
                resp = EnrolmentActionResponse(
                    enrolment_id=enr.id,
                    user_id=enr.user_id,
                    programme_id=programme.id,
                    programme_slug=programme.slug,
                    enrolment_type=enr.enrolment_type,
                    status=enr.status,
                    enrolled_at=enr.enrolled_at,
                    completed_at=enr.completed_at,
                    progress_percentage=prog_prog.progress_percentage,
                    message="Already enrolled in programme.",
                )
                db.commit()
                return (resp, False)

        now = datetime.now(timezone.utc)
        if existing_enrolments:
            # Reactivate previously cancelled/revoked enrolment
            enrolment = existing_enrolments[0]
            enrolment.status = "active"
            enrolment.enrolment_type = "free"
            enrolment.enrolled_at = now
            db.flush()
        else:
            enrolment = Enrolment(
                user_id=principal.id,
                programme_id=programme.id,
                enrolment_type="free",
                payment_allocation_id=None,
                status="active",
                enrolled_at=now,
                completed_at=None,
            )
            db.add(enrolment)
            db.flush()

        prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment, programme.id
        )
        resp = EnrolmentActionResponse(
            enrolment_id=enrolment.id,
            user_id=enrolment.user_id,
            programme_id=programme.id,
            programme_slug=programme.slug,
            enrolment_type=enrolment.enrolment_type,
            status=enrolment.status,
            enrolled_at=enrolment.enrolled_at,
            completed_at=enrolment.completed_at,
            progress_percentage=prog_prog.progress_percentage,
            message="Successfully enrolled in free programme.",
        )
        db.commit()

        return (resp, True)

    @staticmethod
    def initiate_paid_programme_checkout(
        db: Session,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
        payload: Optional[CheckoutInitRequest] = None,
    ) -> Tuple[CheckoutInitResponse, int]:
        """
        Initiates checkout for a paid programme.
        - Never grants entitlement directly.
        - Creates a FinancialObligation (status='pending') and a pending_payment Enrolment.
        - If already actively enrolled, returns 200 OK without creating a duplicate obligation.
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)

        if programme.publication_status != "published":
            raise StateTransitionError(
                f"Cannot purchase a programme with status '{programme.publication_status}'."
            )

        if programme.pricing_type != "paid" or programme.price <= Decimal("0.00"):
            raise DomainException(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="FREE_PROGRAMME_NO_CHECKOUT",
                message="This programme is free; use the /enroll endpoint directly.",
            )

        require_eligible_therapist(
            db,
            professional_profile_id=programme.creator_profile_id,
            accept_active_auth_alias=True,
            for_share=True,
            action_description="accept paid programme checkout",
        )

        # Lock User row to serialize concurrent checkout attempts
        db.execute(select(User).where(User.id == principal.id).with_for_update()).scalar_one()

        existing_enrolments = list(
            db.execute(
                select(Enrolment)
                .where(
                    Enrolment.user_id == principal.id,
                    Enrolment.programme_id == programme.id,
                )
                .with_for_update()
                .order_by(Enrolment.enrolled_at.desc())
            ).scalars().all()
        )

        # 1. Repeat-purchase protection: already active or completed
        for enr in existing_enrolments:
            if enr.status in ("active", "completed"):
                return (
                    CheckoutInitResponse(
                        status="already_enrolled",
                        programme_id=programme.id,
                        programme_slug=programme.slug,
                        financial_obligation_id=None,
                        enrolment_id=enr.id,
                        amount=programme.price,
                        currency=programme.currency,
                        message="Learner already holds an active or completed enrolment for this programme.",
                    ),
                    status.HTTP_200_OK,
                )

        # Capture revocation / prior-consumed allocation state BEFORE mutating pending_enrolment.status
        has_revoked_enr = any(enr.status == "revoked" for enr in existing_enrolments)
        consumed_paid_ob_ids = set()
        for enr in existing_enrolments:
            if enr.payment_allocation_id is not None and enr.status not in ("active", "completed"):
                alloc_row = db.get(PaymentAllocation, enr.payment_allocation_id)
                if alloc_row is not None:
                    consumed_paid_ob_ids.add(alloc_row.obligation_id)

        # 2. Find or create pending_payment Enrolment
        pending_enrolment: Optional[Enrolment] = None
        for enr in existing_enrolments:
            if enr.status == "pending_payment":
                pending_enrolment = enr
                break

        now = datetime.now(timezone.utc)
        if not pending_enrolment:
            # Note: If there is a revoked/cancelled enrolment, we keep it or create/reuse it on fulfilment;
            # if none is pending_payment and none is revoked/cancelled, create pending_payment enrolment.
            if not existing_enrolments:
                pending_enrolment = Enrolment(
                    user_id=principal.id,
                    programme_id=programme.id,
                    enrolment_type="paid",
                    payment_allocation_id=None,
                    status="pending_payment",
                    enrolled_at=now,
                    completed_at=None,
                )
                db.add(pending_enrolment)
                db.flush()
            else:
                # Existing enrolment is cancelled or revoked; mark as pending_payment for re-purchase
                pending_enrolment = existing_enrolments[0]
                pending_enrolment.status = "pending_payment"
                pending_enrolment.enrolment_type = "paid"
                db.flush()

        # 3. Find or create pending FinancialObligation (serialize across checkout & /payments/obligations)
        existing_obs = list(
            db.execute(
                select(FinancialObligation)
                .where(
                    FinancialObligation.debtor_user_id == principal.id,
                    FinancialObligation.target_type == "programme",
                    FinancialObligation.target_id == programme.id,
                    FinancialObligation.status.in_(("paid", "pending", "partially_paid")),
                )
                .order_by(FinancialObligation.created_at.desc())
                .with_for_update()
            ).scalars().all()
        )
        if (
            any(ob.status == "paid" and ob.id not in consumed_paid_ob_ids for ob in existing_obs)
            and not has_revoked_enr
        ):
            raise ConflictError(
                "A settled financial obligation already exists for this programme."
            )

        existing_obligation = next(
            (ob for ob in existing_obs if ob.status in ("pending", "partially_paid")),
            None,
        )

        if existing_obligation:
            obligation = existing_obligation
            if obligation.status == "pending" and obligation.amount_paid == Decimal("0.00"):
                obligation.amount_due = programme.price
                obligation.currency = programme.currency
        else:
            obligation = FinancialObligation(
                debtor_user_id=principal.id,
                obligation_type="programme_purchase",
                target_type="programme",
                target_id=programme.id,
                amount_due=programme.price,
                amount_paid=Decimal("0.00"),
                currency=programme.currency,
                status="pending",
                due_date=now + timedelta(days=1),
            )
            db.add(obligation)
            db.flush()

        resp = CheckoutInitResponse(
            status="pending_payment",
            programme_id=programme.id,
            programme_slug=programme.slug,
            financial_obligation_id=obligation.id,
            enrolment_id=pending_enrolment.id,
            amount=obligation.amount_due,
            currency=obligation.currency,
            message="Checkout obligation created. Programme access will activate only after verified payment allocation.",
        )
        db.commit()
        return (resp, status.HTTP_201_CREATED)

    # =========================================================================
    # AUTHORITATIVE PAYMENT ALLOCATION & REFUND EVENT CONSUMERS (GROUP E)
    # =========================================================================

    @staticmethod
    def process_payment_allocation_event(
        db: Session,
        payload: PaymentAllocationEventPayload,
        *,
        commit: bool = True,
    ) -> EnrolmentActionResponse:
        """
        Authoritative payment allocation fulfilment handler (C05 / Group E integration).
        - Validates PaymentAllocation / FinancialObligation in database.
        - Uses SELECT ... FOR UPDATE on User and Enrolment rows for race-condition safety.
        - Idempotent on duplicate delivery of the same payment_allocation_id.
        - Supports re-purchase reactivation (revoked / cancelled / pending_payment -> active).
        - Never creates a ClientProfessionalRelationship.
        """
        # 1. Lock Payer User row
        payer = db.execute(
            select(User).where(User.id == payload.payer_user_id).with_for_update()
        ).scalar_one_or_none()
        if not payer:
            raise ResourceNotFoundError("User", str(payload.payer_user_id))

        # 2. Resolve Programme ID (can be passed in programme_id or target_entity_id)
        programme_id = payload.programme_id or payload.target_entity_id
        programme = db.get(Programme, programme_id)
        if not programme:
            # Check if target_entity_id is an Enrolment ID
            target_enr = db.get(Enrolment, payload.target_entity_id)
            if target_enr:
                if target_enr.user_id != payer.id:
                    raise DomainException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        code="PAYMENT_TARGET_MISMATCH",
                        message="Target enrolment does not belong to event payer_user_id.",
                    )
                programme = db.get(Programme, target_enr.programme_id)
        elif payload.target_entity_id and payload.target_entity_id != programme.id:
            target_enr = db.get(Enrolment, payload.target_entity_id)
            if target_enr and (
                target_enr.user_id != payer.id or target_enr.programme_id != programme.id
            ):
                raise DomainException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="PAYMENT_TARGET_MISMATCH",
                    message="Target enrolment does not match event payer_user_id or programme_id.",
                )
        if not programme:
            raise ResourceNotFoundError("Programme", str(programme_id))

        # 3. Strictly require and verify authoritative PaymentAllocation record
        if not payload.payment_allocation_id:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message="payment_allocation_id is required to activate paid programme enrolment.",
            )

        allocation = db.execute(
            select(PaymentAllocation)
            .where(PaymentAllocation.id == payload.payment_allocation_id)
            .with_for_update()
        ).scalar_one_or_none()

        if not allocation:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message=f"PaymentAllocation '{payload.payment_allocation_id}' does not exist in the financial ledger.",
            )

        obligation = db.get(FinancialObligation, allocation.obligation_id)
        if not obligation or obligation.debtor_user_id != payer.id:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PAYMENT_OBLIGATION_MISMATCH",
                message="PaymentAllocation debtor does not match event payer_user_id.",
            )

        payment = db.get(Payment, allocation.payment_id)
        if payment is None or payment.status != "completed":
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message=(
                    f"Linked payment '{allocation.payment_id}' is missing or not completed "
                    "and cannot activate enrolment."
                ),
            )

        if obligation.status == "cancelled":
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNVERIFIED_PAYMENT_ALLOCATION",
                message="Cancelled financial obligation cannot activate enrolment.",
            )

        if obligation.target_type != "programme" or obligation.target_id != programme.id:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PAYMENT_TARGET_MISMATCH",
                message="PaymentAllocation obligation does not target this programme.",
            )

        if (
            allocation.currency.upper() != programme.currency.upper()
            or obligation.currency.upper() != programme.currency.upper()
        ):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PAYMENT_CURRENCY_MISMATCH",
                message=(
                    f"Payment currency ({allocation.currency}/{obligation.currency}) "
                    f"does not match programme currency ({programme.currency})."
                ),
            )

        refunded_for_alloc = db.scalar(
            select(func.coalesce(func.sum(Refund.amount), Decimal("0.00")))
            .where(
                Refund.payment_allocation_id == allocation.id,
                Refund.status.in_(("approved", "completed")),
            )
        ) or Decimal("0.00")
        net_allocated = allocation.allocated_amount - refunded_for_alloc

        if net_allocated < programme.price or (
            obligation.status in ("paid", "partially_paid")
            and obligation.amount_paid < programme.price
        ):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INSUFFICIENT_ALLOCATED_AMOUNT",
                message=(
                    f"Net allocated amount ({net_allocated}) / obligation paid ({obligation.amount_paid}) "
                    f"is less than programme price ({programme.price})."
                ),
            )

        # 4. Lock existing Enrolment rows for (payer.id, programme.id)
        existing_enrolments = list(
            db.execute(
                select(Enrolment)
                .where(
                    Enrolment.user_id == payer.id,
                    Enrolment.programme_id == programme.id,
                )
                .with_for_update()
                .order_by(Enrolment.enrolled_at.desc())
            ).scalars().all()
        )

        # 5. Check idempotency: already active or completed
        for enr in existing_enrolments:
            if enr.status in ("active", "completed"):
                if enr.enrolment_type == "free":
                    raise ConflictError(
                        f"Enrolment '{enr.id}' is already {enr.status} as a free enrolment and cannot be settled by payment allocation '{payload.payment_allocation_id}'."
                    )
                if (
                    enr.payment_allocation_id is not None
                    and enr.payment_allocation_id != payload.payment_allocation_id
                ):
                    raise ConflictError(
                        f"Enrolment '{enr.id}' is already {enr.status} with payment allocation "
                        f"'{enr.payment_allocation_id}' and cannot be settled again by '{payload.payment_allocation_id}'."
                    )
                if payload.payment_allocation_id and enr.payment_allocation_id is None:
                    enr.payment_allocation_id = payload.payment_allocation_id
                prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
                    db, enr, programme.id
                )
                resp = EnrolmentActionResponse(
                    enrolment_id=enr.id,
                    user_id=enr.user_id,
                    programme_id=programme.id,
                    programme_slug=programme.slug,
                    enrolment_type=enr.enrolment_type,
                    status=enr.status,
                    enrolled_at=enr.enrolled_at,
                    completed_at=enr.completed_at,
                    progress_percentage=prog_prog.progress_percentage,
                    message="Idempotent fulfilment: enrolment is already active.",
                )
                if commit:
                    db.commit()
                else:
                    db.flush()
                return resp

        now = datetime.now(timezone.utc)
        if existing_enrolments:
            # Reactivate pending_payment, revoked, or cancelled enrolment (DEF-C-04)
            enrolment = existing_enrolments[0]
            enrolment.status = "active"
            enrolment.enrolment_type = "paid"
            enrolment.payment_allocation_id = payload.payment_allocation_id
            enrolment.enrolled_at = now
            db.flush()
        else:
            enrolment = Enrolment(
                user_id=payer.id,
                programme_id=programme.id,
                enrolment_type="paid",
                payment_allocation_id=payload.payment_allocation_id,
                status="active",
                enrolled_at=now,
                completed_at=None,
            )
            db.add(enrolment)
            db.flush()

        prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment, programme.id
        )
        resp = EnrolmentActionResponse(
            enrolment_id=enrolment.id,
            user_id=enrolment.user_id,
            programme_id=programme.id,
            programme_slug=programme.slug,
            enrolment_type=enrolment.enrolment_type,
            status=enrolment.status,
            enrolled_at=enrolment.enrolled_at,
            completed_at=enrolment.completed_at,
            progress_percentage=prog_prog.progress_percentage,
            message="Payment allocation verified and paid programme enrolment activated.",
        )
        if commit:
            db.commit()
        else:
            db.flush()

        return resp

    @staticmethod
    def process_payment_refund_event(
        db: Session,
        payload: PaymentRefundEventPayload,
        *,
        commit: bool = True,
    ) -> EnrolmentActionResponse:
        """
        Authoritative payment refund handler (C05 / Group E integration).
        Transitions Enrolment.status to 'revoked', immediately revoking entitlement
        while preserving historical progress records frozen for audit/re-enrolment.
        """
        stmt = select(Enrolment).with_for_update()
        if payload.enrolment_id:
            stmt = stmt.where(Enrolment.id == payload.enrolment_id)
        elif payload.payment_allocation_id:
            stmt = stmt.where(Enrolment.payment_allocation_id == payload.payment_allocation_id)
        elif payload.payer_user_id and payload.programme_id:
            stmt = stmt.where(
                Enrolment.user_id == payload.payer_user_id,
                Enrolment.programme_id == payload.programme_id,
            )
        else:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_REFUND_EVENT_TARGET",
                message="Refund event must specify enrolment_id, payment_allocation_id, or (payer_user_id, programme_id).",
            )

        enrolment = db.execute(stmt.order_by(Enrolment.enrolled_at.desc())).scalars().first()
        if not enrolment:
            raise ResourceNotFoundError("Enrolment", str(payload.enrolment_id or payload.payment_allocation_id))

        if payload.payer_user_id is not None and enrolment.user_id != payload.payer_user_id:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="REFUND_EVENT_MISMATCH",
                message="Refund event payer_user_id does not match target enrolment.",
            )
        if payload.programme_id is not None and enrolment.programme_id != payload.programme_id:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="REFUND_EVENT_MISMATCH",
                message="Refund event programme_id does not match target enrolment.",
            )

        programme = db.get(Programme, enrolment.programme_id)
        programme_slug = programme.slug if programme else ""
        enrolment.status = "revoked"
        if commit:
            db.commit()
            db.refresh(enrolment)
        else:
            db.flush()

        prog_prog = db.execute(
            select(ProgrammeProgress).where(ProgrammeProgress.enrolment_id == enrolment.id)
        ).scalar_one_or_none()

        return EnrolmentActionResponse(
            enrolment_id=enrolment.id,
            user_id=enrolment.user_id,
            programme_id=enrolment.programme_id,
            programme_slug=programme_slug,
            enrolment_type=enrolment.enrolment_type,
            status=enrolment.status,
            enrolled_at=enrolment.enrolled_at,
            completed_at=enrolment.completed_at,
            progress_percentage=prog_prog.progress_percentage if prog_prog else Decimal("0.00"),
            message="Enrolment access revoked following authoritative refund event.",
        )
