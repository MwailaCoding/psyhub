"""Group C Authoring, Content Structure, Resource Storage & Publishing Service (C01, C02, C03, C04)."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.storage import (
    PresignedUploadRequest,
    StorageClassificationEnum,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    DomainException,
    PermissionDeniedError,
    ResourceNotFoundError,
    StateTransitionError,
)
from backend.app.modules.marketplace.schemas import (
    ALLOWED_RESOURCE_MIME_TYPES,
    AttachableTypeEnum,
    AuthorSyllabusResponse,
    LessonAuthorResponse,
    LessonCreateRequest,
    LessonReorderRequest,
    LessonUpdateRequest,
    ModerationStatusEventPayload,
    ModuleAuthorResponse,
    ModuleCreateRequest,
    ModuleReorderRequest,
    ModuleUpdateRequest,
    PricingTypeEnum,
    ProgrammeAuthorResponse,
    ProgrammeCreateRequest,
    ProgrammeUpdateRequest,
    PublicationStateResponse,
    ResourceAttachmentResponse,
    ResourceConfirmUploadRequest,
    ResourceUploadUrlRequest,
    ResourceUploadUrlResponse,
)
from backend.app.modules.professionals.eligibility import (
    SUBSCRIPTION_REQUIRED_CODE,
    _ensure_utc,
    get_eligible_subscription,
    has_valid_authorization,
    require_active_therapist_subscription,
    require_eligible_therapist,
)
from psychhub_db.models.identity import User
from psychhub_db.models.learning import LessonProgress, ModuleProgress, ProgrammeProgress
from psychhub_db.models.marketplace import (
    Enrolment,
    Lesson,
    Module,
    PriceHistory,
    Programme,
    PublicationHistory,
    Resource,
    ResourceAttachment,
)
from psychhub_db.models.professionals import ProfessionalAuthorization, ProfessionalProfile


def _slugify(value: str) -> str:
    """Normalizes string into URL-safe lowercase slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s\-_]", "", value.strip().lower())
    slug = re.sub(r"[\s\-_]+", "-", cleaned).strip("-")
    return slug or f"item-{uuid.uuid4().hex[:8]}"


class MarketplaceAuthorService:
    """Service coordinating C01, C02, C03, and C04 authoring and lifecycle rules."""

    # =========================================================================
    # AUTHORIZATION & OWNERSHIP HELPERS (C01)
    # =========================================================================

    @staticmethod
    def require_authorized_professional_profile(
        db: Session,
        principal: AuthenticatedPrincipal,
    ) -> ProfessionalProfile:
        """
        Verifies caller holds a ProfessionalProfile with an ACTIVE, non-expired
        ProfessionalAuthorization granted by Group B compliance.
        """
        profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
        ).scalar_one_or_none()

        if not profile:
            raise PermissionDeniedError(
                "Only verified professionals with an active practice profile can author programmes."
            )

        user = db.get(User, profile.user_id)
        if not user or user.account_status != "active":
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="ACCOUNT_NOT_ACTIVE",
                message="Practitioner account must be active.",
            )

        auth = db.execute(
            select(ProfessionalAuthorization).where(
                ProfessionalAuthorization.professional_profile_id == profile.id
            )
        ).scalar_one_or_none()

        now = datetime.now(timezone.utc)
        if not has_valid_authorization(auth, now=now, accept_active_alias=True):
            if auth and auth.expires_at is not None and _ensure_utc(auth.expires_at) <= now:
                raise PermissionDeniedError(
                    "Professional practice authorization has expired. Programme authoring is denied."
                )
            raise PermissionDeniedError(
                "Professional practice authorization is not active. Programme authoring is denied."
            )

        require_active_therapist_subscription(
            db,
            profile.id,
            now=now,
            for_share=True,
            action_description="author or publish programmes",
        )

        return profile

    @staticmethod
    def get_owned_programme(
        db: Session,
        programme_id: UUID,
        principal: AuthenticatedPrincipal,
        require_active_auth: bool = True,
    ) -> Tuple[Programme, ProfessionalProfile]:
        """Fetches programme and enforces strict creator ownership."""
        programme = db.get(Programme, programme_id)
        if not programme:
            raise ResourceNotFoundError("Programme", str(programme_id))

        if require_active_auth:
            profile = MarketplaceAuthorService.require_authorized_professional_profile(db, principal)
        else:
            profile = db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
            ).scalar_one_or_none()
            if not profile:
                raise PermissionDeniedError("Professional profile required.")

        if programme.creator_profile_id != profile.id:
            raise PermissionDeniedError("You do not own this programme.")

        return programme, profile

    # =========================================================================
    # C01: PROGRAMME CREATION & MANAGEMENT
    # =========================================================================

    @staticmethod
    def _resolve_unique_programme_slug(
        db: Session,
        desired_slug: str,
        explicit: bool = False,
        exclude_programme_id: Optional[UUID] = None,
    ) -> str:
        base_slug = _slugify(desired_slug)
        stmt = select(Programme).where(Programme.slug == base_slug)
        if exclude_programme_id:
            stmt = stmt.where(Programme.id != exclude_programme_id)
        existing = db.execute(stmt).scalar_one_or_none()
        if not existing:
            return base_slug

        if explicit:
            raise DomainException(
                status_code=status.HTTP_409_CONFLICT,
                code="SLUG_ALREADY_EXISTS",
                message=f"Programme slug '{base_slug}' is already in use.",
            )

        return f"{base_slug}-{uuid.uuid4().hex[:6]}"

    @staticmethod
    def create_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        payload: ProgrammeCreateRequest,
    ) -> Programme:
        profile = MarketplaceAuthorService.require_authorized_professional_profile(db, principal)

        slug = MarketplaceAuthorService._resolve_unique_programme_slug(
            db=db,
            desired_slug=payload.slug if payload.slug else payload.title,
            explicit=bool(payload.slug),
        )

        now = datetime.now(timezone.utc)
        programme = Programme(
            creator_profile_id=profile.id,
            slug=slug,
            title=payload.title.strip(),
            summary=payload.summary.strip() if payload.summary else "",
            description=payload.description.strip() if payload.description else "",
            pricing_type=payload.pricing_type.value,
            price=payload.price,
            currency=payload.currency.upper(),
            difficulty_level=payload.difficulty_level or "all_levels",
            publication_status="draft",
            published_at=None,
        )
        db.add(programme)
        db.flush()

        # Record initial PriceHistory entry
        price_entry = PriceHistory(
            programme_id=programme.id,
            price=programme.price,
            currency=programme.currency,
            effective_from=now,
            effective_to=None,
            changed_by_user_id=principal.id,
        )
        db.add(price_entry)

        # Record initial PublicationHistory entry
        pub_entry = PublicationHistory(
            programme_id=programme.id,
            old_status="draft",
            new_status="draft",
            reason="Initial draft created",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_entry)
        db.commit()
        db.refresh(programme)
        return programme

    @staticmethod
    def list_author_programmes(
        db: Session,
        principal: AuthenticatedPrincipal,
        publication_status: Optional[str] = None,
    ) -> List[Programme]:
        profile = db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
        ).scalar_one_or_none()
        if not profile:
            raise PermissionDeniedError("Professional profile not found.")

        stmt = select(Programme).where(Programme.creator_profile_id == profile.id)
        if publication_status:
            stmt = stmt.where(Programme.publication_status == publication_status)
        stmt = stmt.order_by(Programme.created_at.desc())
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def update_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        payload: ProgrammeUpdateRequest,
    ) -> Programme:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        if programme.publication_status == "suspended":
            raise StateTransitionError("Suspended programmes cannot be edited while under moderation freeze.")

        if payload.title is not None:
            programme.title = payload.title.strip()
        if payload.summary is not None:
            programme.summary = payload.summary.strip()
        if payload.description is not None:
            programme.description = payload.description.strip()
        if payload.difficulty_level is not None:
            programme.difficulty_level = payload.difficulty_level

        if payload.slug is not None and payload.slug != programme.slug:
            # Do not allow changing slug of published programme with active enrolments
            active_enrolments = db.execute(
                select(func.count(Enrolment.id)).where(
                    Enrolment.programme_id == programme.id,
                    Enrolment.status.in_(["active", "completed"]),
                )
            ).scalar() or 0
            if active_enrolments > 0:
                raise DomainException(
                    status_code=status.HTTP_409_CONFLICT,
                    code="SLUG_LOCKED_BY_ENROLMENTS",
                    message="Cannot modify slug of a programme that has enrolled learners.",
                )
            programme.slug = MarketplaceAuthorService._resolve_unique_programme_slug(
                db=db,
                desired_slug=payload.slug,
                explicit=True,
                exclude_programme_id=programme.id,
            )

        # Handle pricing updates and PriceHistory auditing
        new_pricing_type = payload.pricing_type.value if payload.pricing_type else programme.pricing_type
        new_price = payload.price if payload.price is not None else programme.price
        new_currency = payload.currency.upper() if payload.currency else programme.currency

        if new_pricing_type == PricingTypeEnum.FREE.value and payload.price is None:
            new_price = Decimal("0.00")

        if new_pricing_type == PricingTypeEnum.FREE.value and new_price != Decimal("0.00"):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_PRICING",
                message="Free programmes must have a price of 0.00.",
            )
        if new_pricing_type == PricingTypeEnum.PAID.value and new_price <= Decimal("0.00"):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_PRICING",
                message="Paid programmes must have a price strictly greater than 0.00.",
            )

        price_changed = (new_price != programme.price) or (new_currency != programme.currency)
        programme.pricing_type = new_pricing_type
        programme.price = new_price
        programme.currency = new_currency

        if price_changed:
            now = datetime.now(timezone.utc)
            # Close previous active PriceHistory record
            active_history = db.execute(
                select(PriceHistory).where(
                    PriceHistory.programme_id == programme.id,
                    PriceHistory.effective_to.is_(None),
                )
            ).scalars().all()
            for item in active_history:
                item.effective_to = now

            db.add(
                PriceHistory(
                    programme_id=programme.id,
                    price=new_price,
                    currency=new_currency,
                    effective_from=now,
                    effective_to=None,
                    changed_by_user_id=principal.id,
                )
            )

        db.commit()
        db.refresh(programme)
        return programme

    @staticmethod
    def delete_draft_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
    ) -> None:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        if programme.publication_status != "draft":
            raise StateTransitionError(
                f"Only draft programmes can be deleted. Current status is '{programme.publication_status}'."
            )

        enrolment_count = db.execute(
            select(func.count(Enrolment.id)).where(Enrolment.programme_id == programme.id)
        ).scalar() or 0
        if enrolment_count > 0:
            raise StateTransitionError("Cannot delete a programme with existing enrolment records.")

        # Delete child histories, attachments, lessons, modules, then programme
        db.execute(delete(ResourceAttachment).where(ResourceAttachment.programme_id == programme.id))
        module_ids = list(
            db.execute(select(Module.id).where(Module.programme_id == programme.id)).scalars().all()
        )
        if module_ids:
            db.execute(delete(Lesson).where(Lesson.module_id.in_(module_ids)))
            db.execute(delete(Module).where(Module.id.in_(module_ids)))
        db.execute(delete(PriceHistory).where(PriceHistory.programme_id == programme.id))
        db.execute(delete(PublicationHistory).where(PublicationHistory.programme_id == programme.id))
        db.delete(programme)
        db.commit()

    @staticmethod
    def get_author_syllabus(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
    ) -> AuthorSyllabusResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(
            db, programme_id, principal, require_active_auth=False
        )

        modules = list(
            db.execute(
                select(Module)
                .where(Module.programme_id == programme.id)
                .order_by(Module.display_order.asc())
            ).scalars().all()
        )

        attachments_stmt = (
            select(ResourceAttachment, Resource)
            .join(Resource, Resource.id == ResourceAttachment.resource_id)
            .where(ResourceAttachment.programme_id == programme.id)
            .order_by(ResourceAttachment.display_order.asc())
        )
        attachment_rows = db.execute(attachments_stmt).all()

        prog_resources: List[ResourceAttachmentResponse] = []
        mod_resources_map: Dict[UUID, List[ResourceAttachmentResponse]] = {}
        lesson_resources_map: Dict[UUID, List[ResourceAttachmentResponse]] = {}

        for att, res in attachment_rows:
            dto = ResourceAttachmentResponse(
                id=att.id,
                resource_id=res.id,
                programme_id=att.programme_id,
                attachable_type=att.attachable_type,
                attachable_id=att.attachable_id,
                display_order=att.display_order,
                title=res.title,
                description=res.description,
                resource_type=res.resource_type,
                storage_ref=res.storage_ref,
                file_size_bytes=res.file_size_bytes,
                mime_type=res.mime_type,
                created_at=att.created_at,
            )
            if att.attachable_type == "programme":
                prog_resources.append(dto)
            elif att.attachable_type == "module":
                mod_resources_map.setdefault(att.attachable_id, []).append(dto)
            elif att.attachable_type == "lesson":
                lesson_resources_map.setdefault(att.attachable_id, []).append(dto)

        module_dtos: List[ModuleAuthorResponse] = []
        for mod in modules:
            lessons = list(
                db.execute(
                    select(Lesson)
                    .where(Lesson.module_id == mod.id)
                    .order_by(Lesson.display_order.asc())
                ).scalars().all()
            )
            lesson_dtos = [
                LessonAuthorResponse(
                    id=les.id,
                    module_id=les.module_id,
                    title=les.title,
                    slug=les.slug,
                    content_type=les.content_type,
                    body_content=les.body_content,
                    media_storage_ref=les.media_storage_ref,
                    duration_seconds=les.duration_seconds,
                    display_order=les.display_order,
                    is_preview=les.is_preview,
                    is_published=les.is_published,
                    created_at=les.created_at,
                    updated_at=les.updated_at,
                    resources=lesson_resources_map.get(les.id, []),
                )
                for les in lessons
            ]
            module_dtos.append(
                ModuleAuthorResponse(
                    id=mod.id,
                    programme_id=mod.programme_id,
                    title=mod.title,
                    description=mod.description,
                    display_order=mod.display_order,
                    is_published=mod.is_published,
                    created_at=mod.created_at,
                    updated_at=mod.updated_at,
                    lessons=lesson_dtos,
                    resources=mod_resources_map.get(mod.id, []),
                )
            )

        return AuthorSyllabusResponse(
            programme=ProgrammeAuthorResponse.model_validate(programme),
            modules=module_dtos,
            programme_resources=prog_resources,
        )

    # =========================================================================
    # C02: MODULES, LESSONS & CONTENT STRUCTURE
    # =========================================================================

    @staticmethod
    def create_module(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        payload: ModuleCreateRequest,
    ) -> Module:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot modify modules while programme is suspended.")

        max_order = db.execute(
            select(func.coalesce(func.max(Module.display_order), 0)).where(
                Module.programme_id == programme.id
            )
        ).scalar() or 0

        display_order = payload.display_order if payload.display_order is not None else (max_order + 1)

        # Check collision on (programme_id, display_order)
        existing_at_order = db.execute(
            select(Module).where(
                Module.programme_id == programme.id,
                Module.display_order == display_order,
            )
        ).scalar_one_or_none()
        if existing_at_order:
            display_order = max_order + 1

        module = Module(
            programme_id=programme.id,
            title=payload.title.strip(),
            description=payload.description.strip() if payload.description else None,
            display_order=display_order,
            is_published=payload.is_published,
        )
        db.add(module)
        db.commit()
        db.refresh(module)
        return module

    @staticmethod
    def update_module(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
        payload: ModuleUpdateRequest,
    ) -> Module:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot modify modules while programme is suspended.")

        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        if payload.title is not None:
            module.title = payload.title.strip()
        if payload.description is not None:
            module.description = payload.description.strip()
        if payload.is_published is not None:
            module.is_published = payload.is_published

        db.commit()
        db.refresh(module)
        return module

    @staticmethod
    def delete_module(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
    ) -> None:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        # Protect active learner progress records
        active_enrolments = db.execute(
            select(func.count(Enrolment.id)).where(
                Enrolment.programme_id == programme.id,
                Enrolment.status.in_(["active", "completed"]),
            )
        ).scalar() or 0
        if active_enrolments > 0:
            raise StateTransitionError(
                "Cannot delete a module from a programme with active or completed learner enrolments."
            )

        db.execute(
            delete(ResourceAttachment).where(
                ResourceAttachment.programme_id == programme.id,
                ResourceAttachment.attachable_type == "module",
                ResourceAttachment.attachable_id == module.id,
            )
        )
        db.execute(delete(Lesson).where(Lesson.module_id == module.id))
        db.delete(module)
        db.flush()

        # Re-normalize remaining modules to contiguous 1..N order
        remaining = list(
            db.execute(
                select(Module)
                .where(Module.programme_id == programme.id)
                .order_by(Module.display_order.asc())
            ).scalars().all()
        )
        for idx, mod in enumerate(remaining, start=1):
            mod.display_order = -idx - 10000
        db.flush()
        for idx, mod in enumerate(remaining, start=1):
            mod.display_order = idx

        db.commit()

    @staticmethod
    def reorder_modules(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        payload: ModuleReorderRequest,
    ) -> List[Module]:
        """
        Two-phase negative-offset atomic reordering to satisfy
        uq_module_programme_order(programme_id, display_order) without constraint collisions.
        """
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        modules = list(
            db.execute(
                select(Module)
                .where(Module.programme_id == programme.id)
                .with_for_update()
            ).scalars().all()
        )
        module_map = {m.id: m for m in modules}

        if payload.module_ids:
            ordered_ids = payload.module_ids
        else:
            sorted_specs = sorted(payload.orders or [], key=lambda x: x.display_order)
            ordered_ids = [item.id for item in sorted_specs]

        if set(ordered_ids) != set(module_map.keys()) or len(ordered_ids) != len(module_map):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_REORDER_SET",
                message="Reorder request must include the exact set of all modules in the programme.",
            )

        # Phase 1: Shift all display_orders to negative temporary values (-idx - 10000)
        for idx, mod_id in enumerate(ordered_ids, start=1):
            module_map[mod_id].display_order = -(idx + 10000)
        db.flush()

        # Phase 2: Assign contiguous positive display_orders (1..N)
        for idx, mod_id in enumerate(ordered_ids, start=1):
            module_map[mod_id].display_order = idx
        db.commit()

        return [module_map[mid] for mid in ordered_ids]

    @staticmethod
    def _resolve_lesson_slug(
        db: Session,
        programme_id: UUID,
        desired_slug: str,
        exclude_lesson_id: Optional[UUID] = None,
    ) -> str:
        base_slug = _slugify(desired_slug)
        stmt = (
            select(Lesson)
            .join(Module, Module.id == Lesson.module_id)
            .where(Module.programme_id == programme_id, Lesson.slug == base_slug)
        )
        if exclude_lesson_id:
            stmt = stmt.where(Lesson.id != exclude_lesson_id)
        existing = db.execute(stmt).scalar_one_or_none()
        if not existing:
            return base_slug
        return f"{base_slug}-{uuid.uuid4().hex[:6]}"

    @staticmethod
    def create_lesson(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
        payload: LessonCreateRequest,
    ) -> Lesson:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot modify lessons while programme is suspended.")

        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        max_order = db.execute(
            select(func.coalesce(func.max(Lesson.display_order), 0)).where(
                Lesson.module_id == module.id
            )
        ).scalar() or 0

        display_order = payload.display_order if payload.display_order is not None else (max_order + 1)
        existing_at_order = db.execute(
            select(Lesson).where(
                Lesson.module_id == module.id,
                Lesson.display_order == display_order,
            )
        ).scalar_one_or_none()
        if existing_at_order:
            display_order = max_order + 1

        slug = MarketplaceAuthorService._resolve_lesson_slug(
            db=db,
            programme_id=programme.id,
            desired_slug=payload.slug if payload.slug else payload.title,
        )

        lesson = Lesson(
            module_id=module.id,
            title=payload.title.strip(),
            slug=slug,
            content_type=payload.content_type,
            body_content=payload.body_content,
            media_storage_ref=payload.media_storage_ref,
            duration_seconds=payload.duration_seconds if payload.duration_seconds is not None else 0,
            display_order=display_order,
            is_preview=payload.is_preview,
            is_published=payload.is_published,
        )
        db.add(lesson)
        db.commit()
        db.refresh(lesson)
        return lesson

    @staticmethod
    def update_lesson(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
        lesson_id: UUID,
        payload: LessonUpdateRequest,
    ) -> Lesson:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot modify lessons while programme is suspended.")

        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        lesson = db.execute(
            select(Lesson).where(Lesson.id == lesson_id, Lesson.module_id == module.id)
        ).scalar_one_or_none()
        if not lesson:
            raise ResourceNotFoundError("Lesson", str(lesson_id))

        if payload.title is not None:
            lesson.title = payload.title.strip()
        if payload.slug is not None and payload.slug != lesson.slug:
            lesson.slug = MarketplaceAuthorService._resolve_lesson_slug(
                db=db,
                programme_id=programme.id,
                desired_slug=payload.slug,
                exclude_lesson_id=lesson.id,
            )
        if payload.content_type is not None:
            lesson.content_type = payload.content_type
        if payload.body_content is not None:
            lesson.body_content = payload.body_content
        if payload.media_storage_ref is not None:
            lesson.media_storage_ref = payload.media_storage_ref
        if payload.duration_seconds is not None:
            lesson.duration_seconds = payload.duration_seconds
        if payload.is_preview is not None:
            lesson.is_preview = payload.is_preview
        if payload.is_published is not None:
            lesson.is_published = payload.is_published

        db.commit()
        db.refresh(lesson)
        return lesson

    @staticmethod
    def delete_lesson(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
        lesson_id: UUID,
    ) -> None:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        lesson = db.execute(
            select(Lesson).where(Lesson.id == lesson_id, Lesson.module_id == module.id)
        ).scalar_one_or_none()
        if not lesson:
            raise ResourceNotFoundError("Lesson", str(lesson_id))

        # Check if any learner has progress on this lesson
        progress_count = db.execute(
            select(func.count(LessonProgress.id)).where(LessonProgress.lesson_id == lesson.id)
        ).scalar() or 0
        if progress_count > 0:
            raise StateTransitionError(
                "Cannot delete a lesson that already has learner progress records. Unpublish it instead."
            )

        db.execute(
            delete(ResourceAttachment).where(
                ResourceAttachment.programme_id == programme.id,
                ResourceAttachment.attachable_type == "lesson",
                ResourceAttachment.attachable_id == lesson.id,
            )
        )
        db.delete(lesson)
        db.flush()

        # Re-normalize remaining lessons to contiguous 1..N order
        remaining = list(
            db.execute(
                select(Lesson)
                .where(Lesson.module_id == module.id)
                .order_by(Lesson.display_order.asc())
            ).scalars().all()
        )
        for idx, les in enumerate(remaining, start=1):
            les.display_order = -(idx + 10000)
        db.flush()
        for idx, les in enumerate(remaining, start=1):
            les.display_order = idx

        db.commit()

    @staticmethod
    def reorder_lessons(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        module_id: UUID,
        payload: LessonReorderRequest,
    ) -> List[Lesson]:
        """
        Two-phase negative-offset atomic reordering to satisfy
        uq_lesson_module_order(module_id, display_order) without constraint collisions.
        """
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        module = db.execute(
            select(Module).where(Module.id == module_id, Module.programme_id == programme.id)
        ).scalar_one_or_none()
        if not module:
            raise ResourceNotFoundError("Module", str(module_id))

        lessons = list(
            db.execute(
                select(Lesson)
                .where(Lesson.module_id == module.id)
                .with_for_update()
            ).scalars().all()
        )
        lesson_map = {l.id: l for l in lessons}

        if payload.lesson_ids:
            ordered_ids = payload.lesson_ids
        else:
            sorted_specs = sorted(payload.orders or [], key=lambda x: x.display_order)
            ordered_ids = [item.id for item in sorted_specs]

        if set(ordered_ids) != set(lesson_map.keys()) or len(ordered_ids) != len(lesson_map):
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_REORDER_SET",
                message="Reorder request must include the exact set of all lessons in the module.",
            )

        # Phase 1: Shift all display_orders to negative temporary values (-idx - 10000)
        for idx, les_id in enumerate(ordered_ids, start=1):
            lesson_map[les_id].display_order = -(idx + 10000)
        db.flush()

        # Phase 2: Assign contiguous positive display_orders (1..N)
        for idx, les_id in enumerate(ordered_ids, start=1):
            lesson_map[les_id].display_order = idx
        db.commit()

        return [lesson_map[lid] for lid in ordered_ids]

    # =========================================================================
    # C03: LEARNING RESOURCES & PRIVATE R2 STORAGE
    # =========================================================================

    @staticmethod
    def validate_resource_mime_and_size(mime_type: str, file_size_bytes: int) -> None:
        normalized_mime = mime_type.strip().lower()
        if normalized_mime not in ALLOWED_RESOURCE_MIME_TYPES:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNSUPPORTED_RESOURCE_MIME_TYPE",
                message=f"MIME type '{mime_type}' is not allowed for learning resources.",
                details={"allowed_mime_types": sorted(ALLOWED_RESOURCE_MIME_TYPES.keys())},
            )
        max_bytes = ALLOWED_RESOURCE_MIME_TYPES[normalized_mime]
        if file_size_bytes <= 0 or file_size_bytes > max_bytes:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="RESOURCE_FILE_SIZE_EXCEEDED",
                message=f"File size {file_size_bytes} bytes exceeds maximum {max_bytes} bytes for '{normalized_mime}'.",
            )

    @staticmethod
    async def generate_resource_upload_url(
        db: Session,
        storage: StorageProviderProtocol,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        payload: ResourceUploadUrlRequest,
    ) -> ResourceUploadUrlResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        MarketplaceAuthorService.validate_resource_mime_and_size(
            payload.mime_type, payload.file_size_bytes
        )

        safe_filename = re.sub(r"[^a-zA-Z0-9._\-]", "_", payload.file_name.strip())
        unique_name = f"programmes/{programme.id}/{uuid.uuid4().hex[:10]}_{safe_filename}"

        req = PresignedUploadRequest(
            classification=StorageClassificationEnum.PUBLIC_RESOURCE,
            file_name=unique_name,
            content_type=payload.mime_type.strip().lower(),
            file_size_bytes=payload.file_size_bytes,
            sha256_checksum=payload.sha256_checksum or ("0" * 64),
            owner_user_id=principal.id,
        )
        res = await storage.generate_presigned_upload(req)
        return ResourceUploadUrlResponse(
            storage_ref=res.storage_ref,
            upload_url=res.upload_url,
            required_headers=res.required_headers,
            expires_at=res.expires_at,
            max_size_bytes=res.max_size_bytes,
        )

    @staticmethod
    async def confirm_resource_upload(
        db: Session,
        storage: StorageProviderProtocol,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        payload: ResourceConfirmUploadRequest,
    ) -> ResourceAttachmentResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)
        MarketplaceAuthorService.validate_resource_mime_and_size(
            payload.mime_type, payload.file_size_bytes
        )

        # Verify attachable target belongs to this programme
        if payload.attachable_type == AttachableTypeEnum.PROGRAMME:
            if payload.attachable_id != programme.id:
                raise DomainException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="INVALID_ATTACHABLE_TARGET",
                    message="Attachable programme ID does not match route programme ID.",
                )
        elif payload.attachable_type == AttachableTypeEnum.MODULE:
            mod = db.execute(
                select(Module).where(
                    Module.id == payload.attachable_id,
                    Module.programme_id == programme.id,
                )
            ).scalar_one_or_none()
            if not mod:
                raise ResourceNotFoundError("Module", str(payload.attachable_id))
        elif payload.attachable_type == AttachableTypeEnum.LESSON:
            les = db.execute(
                select(Lesson)
                .join(Module, Module.id == Lesson.module_id)
                .where(
                    Lesson.id == payload.attachable_id,
                    Module.programme_id == programme.id,
                )
            ).scalar_one_or_none()
            if not les:
                raise ResourceNotFoundError("Lesson", str(payload.attachable_id))

        exists = await storage.verify_object_exists(payload.storage_ref)
        if not exists:
            raise DomainException(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="STORAGE_OBJECT_NOT_FOUND",
                message="Uploaded resource object could not be verified in private cloud storage.",
            )

        resource = Resource(
            title=payload.title.strip(),
            description=payload.description.strip() if payload.description else None,
            resource_type=payload.resource_type.strip().lower(),
            storage_ref=payload.storage_ref,
            file_size_bytes=payload.file_size_bytes,
            mime_type=payload.mime_type.strip().lower(),
        )
        db.add(resource)
        db.flush()

        attachment = ResourceAttachment(
            resource_id=resource.id,
            programme_id=programme.id,
            attachable_type=payload.attachable_type.value,
            attachable_id=payload.attachable_id,
            display_order=payload.display_order,
        )
        db.add(attachment)
        db.commit()
        db.refresh(attachment)

        return ResourceAttachmentResponse(
            id=attachment.id,
            resource_id=resource.id,
            programme_id=programme.id,
            attachable_type=attachment.attachable_type,
            attachable_id=attachment.attachable_id,
            display_order=attachment.display_order,
            title=resource.title,
            description=resource.description,
            resource_type=resource.resource_type,
            storage_ref=resource.storage_ref,
            file_size_bytes=resource.file_size_bytes,
            mime_type=resource.mime_type,
            created_at=attachment.created_at,
        )

    @staticmethod
    async def delete_resource_attachment(
        db: Session,
        storage: StorageProviderProtocol,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        attachment_id: UUID,
    ) -> None:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        attachment = db.execute(
            select(ResourceAttachment).where(
                ResourceAttachment.id == attachment_id,
                ResourceAttachment.programme_id == programme.id,
            )
        ).scalar_one_or_none()
        if not attachment:
            raise ResourceNotFoundError("ResourceAttachment", str(attachment_id))

        resource_id = attachment.resource_id
        db.delete(attachment)
        db.flush()

        remaining_refs = db.execute(
            select(func.count(ResourceAttachment.id)).where(
                ResourceAttachment.resource_id == resource_id
            )
        ).scalar() or 0

        if remaining_refs == 0:
            resource = db.get(Resource, resource_id)
            if resource:
                await storage.delete_object(resource.storage_ref)
                db.delete(resource)

        db.commit()

    @staticmethod
    async def cleanup_orphaned_resources(
        db: Session,
        storage: StorageProviderProtocol,
        older_than_hours: int = 24,
    ) -> int:
        """
        Cleans up unattached Resource rows in `resources` table older than threshold.
        Uses only the authoritative `resources` and `resource_attachments` tables.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
        subq = select(ResourceAttachment.resource_id)
        orphans = list(
            db.execute(
                select(Resource).where(
                    Resource.created_at < cutoff,
                    ~Resource.id.in_(subq),
                )
            ).scalars().all()
        )
        deleted_count = 0
        for res in orphans:
            await storage.delete_object(res.storage_ref)
            db.delete(res)
            deleted_count += 1
        if deleted_count > 0:
            db.commit()
        return deleted_count

    # =========================================================================
    # C04: PUBLISHING, REVISIONS & MODERATION
    # =========================================================================

    @staticmethod
    def validate_programme_for_publication(db: Session, programme: Programme) -> List[str]:
        """
        Evaluates all pre-publication curriculum and metadata gates.
        Returns a list of human-readable violation strings (empty if valid).
        """
        violations: List[str] = []

        if not programme.title or len(programme.title.strip()) < 3:
            violations.append("Programme title must be at least 3 characters.")
        if not programme.summary or len(programme.summary.strip()) < 10:
            violations.append("Programme summary is required and must be at least 10 characters.")
        if not programme.description or len(programme.description.strip()) < 20:
            violations.append("Programme description is required and must be at least 20 characters.")

        if programme.pricing_type == "free" and programme.price != Decimal("0.00"):
            violations.append("Free programmes must have a price of 0.00.")
        elif programme.pricing_type == "paid" and programme.price <= Decimal("0.00"):
            violations.append("Paid programmes must have a price strictly greater than 0.00.")

        published_modules = list(
            db.execute(
                select(Module)
                .where(
                    Module.programme_id == programme.id,
                    Module.is_published.is_(True),
                )
                .order_by(Module.display_order.asc())
            ).scalars().all()
        )

        if not published_modules:
            violations.append("Programme must contain at least 1 published module before publication.")
            return violations

        total_published_lessons = 0
        for mod in published_modules:
            pub_lessons = list(
                db.execute(
                    select(Lesson)
                    .where(
                        Lesson.module_id == mod.id,
                        Lesson.is_published.is_(True),
                    )
                    .order_by(Lesson.display_order.asc())
                ).scalars().all()
            )
            if not pub_lessons:
                violations.append(
                    f"Published module '{mod.title}' must contain at least 1 published lesson."
                )
            for les in pub_lessons:
                total_published_lessons += 1
                has_body = bool(les.body_content and les.body_content.strip())
                has_media = bool(les.media_storage_ref and les.media_storage_ref.strip())
                if not has_body and not has_media:
                    violations.append(
                        f"Published lesson '{les.title}' must have either body_content or media_storage_ref."
                    )

        if total_published_lessons == 0:
            violations.append("Programme must contain at least 1 published lesson.")

        return violations

    @staticmethod
    def publish_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        reason: Optional[str] = None,
    ) -> PublicationStateResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        if programme.publication_status == "suspended":
            raise StateTransitionError(
                "Suspended programmes cannot be self-published by the author. Moderation reinstatement is required."
            )
        if programme.publication_status == "published":
            return PublicationStateResponse(
                programme_id=programme.id,
                slug=programme.slug,
                old_status="published",
                new_status="published",
                published_at=programme.published_at,
                reason=reason,
                message="Programme is already published.",
            )

        violations = MarketplaceAuthorService.validate_programme_for_publication(db, programme)
        if violations:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PRE_PUBLICATION_VALIDATION_FAILED",
                message="Programme failed pre-publication readiness checks.",
                details={"violations": violations},
            )

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)
        programme.publication_status = "published"
        if programme.published_at is None:
            programme.published_at = now

        db.add(
            PublicationHistory(
                programme_id=programme.id,
                old_status=old_status,
                new_status="published",
                reason=reason or "Published by author",
                changed_by_user_id=principal.id,
                changed_at=now,
            )
        )
        db.commit()
        db.refresh(programme)

        return PublicationStateResponse(
            programme_id=programme.id,
            slug=programme.slug,
            old_status=old_status,
            new_status="published",
            published_at=programme.published_at,
            reason=reason,
            message="Programme published to marketplace catalogue.",
        )

    @staticmethod
    def unpublish_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        reason: Optional[str] = None,
    ) -> PublicationStateResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot transition a suspended programme to draft.")

        # If learners are actively enrolled, cannot revert to draft; must archive instead
        active_enrolments = db.execute(
            select(func.count(Enrolment.id)).where(
                Enrolment.programme_id == programme.id,
                Enrolment.status.in_(["active", "completed"]),
            )
        ).scalar() or 0
        if active_enrolments > 0:
            raise StateTransitionError(
                "Cannot revert a programme with enrolled learners to draft. Archive the programme instead so existing learners retain access."
            )

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)
        programme.publication_status = "draft"

        db.add(
            PublicationHistory(
                programme_id=programme.id,
                old_status=old_status,
                new_status="draft",
                reason=reason or "Unpublished to draft by author",
                changed_by_user_id=principal.id,
                changed_at=now,
            )
        )
        db.commit()
        db.refresh(programme)

        return PublicationStateResponse(
            programme_id=programme.id,
            slug=programme.slug,
            old_status=old_status,
            new_status="draft",
            published_at=programme.published_at,
            reason=reason,
            message="Programme reverted to draft.",
        )

    @staticmethod
    def archive_programme(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
        reason: Optional[str] = None,
    ) -> PublicationStateResponse:
        programme, _ = MarketplaceAuthorService.get_owned_programme(db, programme_id, principal)

        if programme.publication_status == "suspended":
            raise StateTransitionError("Cannot archive a suspended programme.")
        if programme.publication_status not in ("published", "draft", "archived"):
            raise StateTransitionError(f"Invalid transition from '{programme.publication_status}' to 'archived'.")

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)
        programme.publication_status = "archived"

        db.add(
            PublicationHistory(
                programme_id=programme.id,
                old_status=old_status,
                new_status="archived",
                reason=reason or "Archived by author (existing learners retain continuity access)",
                changed_by_user_id=principal.id,
                changed_at=now,
            )
        )
        db.commit()
        db.refresh(programme)

        return PublicationStateResponse(
            programme_id=programme.id,
            slug=programme.slug,
            old_status=old_status,
            new_status="archived",
            published_at=programme.published_at,
            reason=reason,
            message="Programme archived. Delisted from new purchases while preserving existing learner access.",
        )

    @staticmethod
    def handle_moderation_action(
        db: Session,
        payload: ModerationStatusEventPayload,
    ) -> PublicationStateResponse:
        """
        Moderation & governance handler (C04 / Group F integration).
        Strictly uses allowed statuses in ck_programme_pub_status ('draft', 'published', 'archived', 'suspended').
        Never uses 'REMOVED'.
        """
        programme = db.get(Programme, payload.programme_id)
        if not programme:
            raise ResourceNotFoundError("Programme", str(payload.programme_id))

        action = payload.action.strip().lower()
        old_status = programme.publication_status
        now = datetime.now(timezone.utc)

        if action == "suspend":
            new_status = "suspended"
        elif action == "reinstate":
            if old_status != "suspended":
                raise StateTransitionError(
                    f"Only suspended programmes can be reinstated. Current status is '{old_status}'."
                )
            # Reinstate to published only if creator satisfies full eligibility (active account, valid auth, active subscription)
            if programme.published_at is not None:
                require_eligible_therapist(
                    db,
                    professional_profile_id=programme.creator_profile_id,
                    accept_active_auth_alias=True,
                    for_share=True,
                    action_description="reinstate programme publication",
                )
                new_status = "published"
            else:
                new_status = "draft"
        elif action == "archive":
            new_status = "archived"
        else:
            raise DomainException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_MODERATION_ACTION",
                message=f"Unsupported moderation action '{payload.action}'. Allowed: suspend, reinstate, archive.",
            )

        programme.publication_status = new_status
        db.add(
            PublicationHistory(
                programme_id=programme.id,
                old_status=old_status,
                new_status=new_status,
                reason=f"[MODERATION:{action.upper()}] {payload.reason}",
                changed_by_user_id=payload.actor_user_id,
                changed_at=now,
            )
        )
        db.commit()
        db.refresh(programme)

        return PublicationStateResponse(
            programme_id=programme.id,
            slug=programme.slug,
            old_status=old_status,
            new_status=new_status,
            published_at=programme.published_at,
            reason=payload.reason,
            message=f"Programme moderation action '{action}' applied ({old_status} -> {new_status}).",
        )

    @staticmethod
    def get_publication_history(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
    ) -> List[PublicationHistory]:
        programme, _ = MarketplaceAuthorService.get_owned_programme(
            db, programme_id, principal, require_active_auth=False
        )
        return list(
            db.execute(
                select(PublicationHistory)
                .where(PublicationHistory.programme_id == programme.id)
                .order_by(PublicationHistory.changed_at.desc())
            ).scalars().all()
        )

    @staticmethod
    def get_price_history(
        db: Session,
        principal: AuthenticatedPrincipal,
        programme_id: UUID,
    ) -> List[PriceHistory]:
        programme, _ = MarketplaceAuthorService.get_owned_programme(
            db, programme_id, principal, require_active_auth=False
        )
        return list(
            db.execute(
                select(PriceHistory)
                .where(PriceHistory.programme_id == programme.id)
                .order_by(PriceHistory.effective_from.desc())
            ).scalars().all()
        )
