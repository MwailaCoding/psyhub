"""Group C Learning Progress, Heartbeat, Completion Rollups & Protected Resource Delivery Service (C06)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.storage import (
    PresignedDownloadRequest,
    StorageProviderProtocol,
)
from backend.app.core.exceptions import (
    DomainException,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from backend.app.modules.marketplace.enrolment_service import (
    MarketplaceEnrolmentService,
    resolve_programme_by_slug_or_id,
)
from backend.app.modules.marketplace.schemas import (
    LearnerDashboardResponse,
    LearnerEnrolmentItemDTO,
    LearnerLessonDetailDTO,
    LearnerLessonProgressDTO,
    LearnerModuleProgressDTO,
    LearnerSyllabusResponse,
    LessonCompleteRequest,
    LessonCompleteResponse,
    LessonHeartbeatRequest,
    LessonHeartbeatResponse,
    ProgressReconcileResponse,
    ResourceAttachmentResponse,
    ResourceDownloadUrlResponse,
)
from psychhub_db.models.learning import (
    LessonProgress,
    ModuleProgress,
    ProgrammeProgress,
)
from psychhub_db.models.marketplace import (
    Enrolment,
    Lesson,
    Module,
    Programme,
    Resource,
    ResourceAttachment,
)


class LearningProgressService:
    """Service enforcing C06 learner progress tracking, heartbeats, and completion rollups."""

    # =========================================================================
    # ENTITLEMENT GUARD FOR LEARNER ENDPOINTS
    # =========================================================================

    @staticmethod
    def require_active_enrolment(
        db: Session,
        user_id: UUID,
        slug_or_id: str,
    ) -> Tuple[Programme, Enrolment]:
        """
        Enforces default-deny learner entitlement:
        The authenticated learner MUST hold an Enrolment with status in ('active', 'completed').
        Note: Learners with active/completed enrolments retain access even if the programme
        was subsequently archived or suspended (C04/C05 learner continuity rule).
        """
        programme = resolve_programme_by_slug_or_id(db, slug_or_id)

        enrolments = list(
            db.execute(
                select(Enrolment)
                .where(
                    Enrolment.user_id == user_id,
                    Enrolment.programme_id == programme.id,
                )
                .order_by(Enrolment.enrolled_at.desc())
            ).scalars().all()
        )

        for enr in enrolments:
            if enr.status in ("active", "completed"):
                return programme, enr

        if enrolments:
            latest_status = enrolments[0].status
            raise PermissionDeniedError(
                f"Programme access denied. Enrolment status is '{latest_status}'."
            )

        raise PermissionDeniedError(
            "Programme access denied. Active enrolment is required to access learning content."
        )

    @staticmethod
    def _resolve_published_lesson(
        db: Session,
        programme_id: UUID,
        lesson_slug_or_id: str,
    ) -> Tuple[Module, Lesson]:
        lesson: Optional[Lesson] = None
        module: Optional[Module] = None

        try:
            parsed_uuid = UUID(str(lesson_slug_or_id))
            row = db.execute(
                select(Module, Lesson)
                .join(Lesson, Lesson.module_id == Module.id)
                .where(
                    Module.programme_id == programme_id,
                    Module.is_published.is_(True),
                    Lesson.id == parsed_uuid,
                    Lesson.is_published.is_(True),
                )
            ).first()
            if row:
                module, lesson = row
        except (ValueError, TypeError):
            pass

        if not lesson:
            row = db.execute(
                select(Module, Lesson)
                .join(Lesson, Lesson.module_id == Module.id)
                .where(
                    Module.programme_id == programme_id,
                    Module.is_published.is_(True),
                    Lesson.slug == str(lesson_slug_or_id).strip().lower(),
                    Lesson.is_published.is_(True),
                )
            ).first()
            if row:
                module, lesson = row

        if not lesson or not module:
            raise ResourceNotFoundError("Lesson", str(lesson_slug_or_id))

        return module, lesson

    # =========================================================================
    # LEARNER ENROLMENTS & DASHBOARD
    # =========================================================================

    @staticmethod
    def list_learner_enrolments(
        db: Session,
        principal: AuthenticatedPrincipal,
        status_filter: Optional[str] = None,
    ) -> List[LearnerEnrolmentItemDTO]:
        stmt = (
            select(Enrolment, Programme)
            .join(Programme, Programme.id == Enrolment.programme_id)
            .where(Enrolment.user_id == principal.id)
        )
        if status_filter:
            stmt = stmt.where(Enrolment.status == status_filter.strip().lower())
        else:
            stmt = stmt.where(Enrolment.status.in_(["active", "completed"]))

        rows = db.execute(stmt.order_by(Enrolment.enrolled_at.desc())).all()
        items: List[LearnerEnrolmentItemDTO] = []

        for enr, prog in rows:
            prog_prog = db.execute(
                select(ProgrammeProgress).where(ProgrammeProgress.enrolment_id == enr.id)
            ).scalar_one_or_none()
            if not prog_prog and enr.status in ("active", "completed"):
                prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
                    db, enr, prog.id
                )
                db.commit()

            items.append(
                LearnerEnrolmentItemDTO(
                    enrolment_id=enr.id,
                    programme_id=prog.id,
                    programme_slug=prog.slug,
                    programme_title=prog.title,
                    programme_summary=prog.summary,
                    enrolment_type=enr.enrolment_type,
                    status=enr.status,
                    enrolled_at=enr.enrolled_at,
                    completed_at=enr.completed_at,
                    completed_lessons_count=prog_prog.completed_lessons_count if prog_prog else 0,
                    total_lessons_count=prog_prog.total_lessons_count if prog_prog else 0,
                    progress_percentage=prog_prog.progress_percentage if prog_prog else Decimal("0.00"),
                    is_completed=prog_prog.is_completed if prog_prog else False,
                    last_accessed_at=prog_prog.last_accessed_at if prog_prog else None,
                )
            )

        return items

    @staticmethod
    def get_learner_dashboard(
        db: Session,
        principal: AuthenticatedPrincipal,
    ) -> LearnerDashboardResponse:
        enrolments = LearningProgressService.list_learner_enrolments(db, principal)
        active_count = sum(1 for e in enrolments if e.status == "active" and not e.is_completed)
        completed_count = sum(1 for e in enrolments if e.status == "completed" or e.is_completed)
        return LearnerDashboardResponse(
            total_enrolments=len(enrolments),
            active_enrolments_count=active_count,
            completed_enrolments_count=completed_count,
            enrolments=enrolments,
        )

    # =========================================================================
    # LEARNER ENROLLED SYLLABUS & LESSON VIEW
    # =========================================================================

    @staticmethod
    def get_learner_programme_syllabus(
        db: Session,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
    ) -> LearnerSyllabusResponse:
        programme, enrolment = LearningProgressService.require_active_enrolment(
            db, principal.id, slug_or_id
        )

        prog_progress = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment, programme.id
        )
        now = datetime.now(timezone.utc)
        prog_progress.last_accessed_at = now
        db.commit()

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

        mod_prog_rows = list(
            db.execute(
                select(ModuleProgress).where(ModuleProgress.enrolment_id == enrolment.id)
            ).scalars().all()
        )
        mod_prog_map: Dict[UUID, ModuleProgress] = {mp.module_id: mp for mp in mod_prog_rows}

        les_prog_rows = list(
            db.execute(
                select(LessonProgress).where(LessonProgress.enrolment_id == enrolment.id)
            ).scalars().all()
        )
        les_prog_map: Dict[UUID, LessonProgress] = {lp.lesson_id: lp for lp in les_prog_rows}

        module_dtos: List[LearnerModuleProgressDTO] = []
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
            mp = mod_prog_map.get(mod.id)

            lesson_dtos: List[LearnerLessonProgressDTO] = []
            for les in lessons:
                lp = les_prog_map.get(les.id)
                lesson_dtos.append(
                    LearnerLessonProgressDTO(
                        lesson_id=les.id,
                        slug=les.slug,
                        title=les.title,
                        content_type=les.content_type,
                        duration_seconds=les.duration_seconds,
                        display_order=les.display_order,
                        status=lp.status if lp else "not_started",
                        progress_seconds=lp.progress_seconds if lp else 0,
                        completed_at=lp.completed_at if lp else None,
                        last_accessed_at=lp.last_accessed_at if lp else None,
                    )
                )

            module_dtos.append(
                LearnerModuleProgressDTO(
                    module_id=mod.id,
                    title=mod.title,
                    description=mod.description,
                    display_order=mod.display_order,
                    completed_lessons_count=mp.completed_lessons_count if mp else 0,
                    total_lessons_count=mp.total_lessons_count if mp else len(lessons),
                    is_completed=mp.is_completed if mp else False,
                    completed_at=mp.completed_at if mp else None,
                    lessons=lesson_dtos,
                )
            )

        # Programme-level resources
        prog_attachments = db.execute(
            select(ResourceAttachment, Resource)
            .join(Resource, Resource.id == ResourceAttachment.resource_id)
            .where(
                ResourceAttachment.programme_id == programme.id,
                ResourceAttachment.attachable_type == "programme",
                ResourceAttachment.attachable_id == programme.id,
            )
            .order_by(ResourceAttachment.display_order.asc())
        ).all()

        prog_resources = [
            ResourceAttachmentResponse(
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
            for att, res in prog_attachments
        ]

        return LearnerSyllabusResponse(
            enrolment_id=enrolment.id,
            enrolment_status=enrolment.status,
            programme_id=programme.id,
            programme_slug=programme.slug,
            programme_title=programme.title,
            programme_description=programme.description,
            completed_lessons_count=prog_progress.completed_lessons_count,
            total_lessons_count=prog_progress.total_lessons_count,
            progress_percentage=prog_progress.progress_percentage,
            is_completed=prog_progress.is_completed,
            last_accessed_at=prog_progress.last_accessed_at,
            completed_at=prog_progress.completed_at,
            modules=module_dtos,
            programme_resources=prog_resources,
        )

    @staticmethod
    async def view_lesson_content(
        db: Session,
        storage: StorageProviderProtocol,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
        lesson_slug_or_id: str,
    ) -> LearnerLessonDetailDTO:
        """
        Fetches full lesson content and presigned media stream URL for an entitled learner.
        CRITICAL RULE (C06):
        Opening/viewing a lesson transitions 'not_started' -> 'in_progress' and updates
        last_accessed_at, but NEVER automatically marks a lesson as 'completed'.
        """
        programme, enrolment = LearningProgressService.require_active_enrolment(
            db, principal.id, slug_or_id
        )
        module, lesson = LearningProgressService._resolve_published_lesson(
            db, programme.id, lesson_slug_or_id
        )

        prog_progress = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment, programme.id
        )

        now = datetime.now(timezone.utc)
        prog_progress.last_accessed_at = now

        lesson_prog = db.execute(
            select(LessonProgress)
            .where(
                LessonProgress.enrolment_id == enrolment.id,
                LessonProgress.lesson_id == lesson.id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not lesson_prog:
            lesson_prog = LessonProgress(
                enrolment_id=enrolment.id,
                lesson_id=lesson.id,
                status="in_progress",
                progress_seconds=0,
                completed_at=None,
                last_accessed_at=now,
            )
            db.add(lesson_prog)
        else:
            if lesson_prog.status == "not_started":
                lesson_prog.status = "in_progress"
            lesson_prog.last_accessed_at = now

        db.commit()
        db.refresh(lesson_prog)

        stream_url: Optional[str] = None
        if lesson.media_storage_ref:
            dl = await storage.generate_presigned_download(
                PresignedDownloadRequest(
                    storage_ref=lesson.media_storage_ref,
                    requester_user_id=principal.id,
                    purpose_reason=f"enrolled_lesson_view:{enrolment.id}",
                )
            )
            stream_url = dl.download_url

        # Fetch lesson attachments
        attachments = db.execute(
            select(ResourceAttachment, Resource)
            .join(Resource, Resource.id == ResourceAttachment.resource_id)
            .where(
                ResourceAttachment.programme_id == programme.id,
                ResourceAttachment.attachable_type == "lesson",
                ResourceAttachment.attachable_id == lesson.id,
            )
            .order_by(ResourceAttachment.display_order.asc())
        ).all()

        resource_dtos = [
            ResourceAttachmentResponse(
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
            for att, res in attachments
        ]

        return LearnerLessonDetailDTO(
            lesson_id=lesson.id,
            module_id=module.id,
            programme_id=programme.id,
            programme_slug=programme.slug,
            slug=lesson.slug,
            title=lesson.title,
            content_type=lesson.content_type,
            body_content=lesson.body_content,
            media_storage_ref=lesson.media_storage_ref,
            media_stream_url=stream_url,
            duration_seconds=lesson.duration_seconds,
            display_order=lesson.display_order,
            status=lesson_prog.status,
            progress_seconds=lesson_prog.progress_seconds,
            completed_at=lesson_prog.completed_at,
            last_accessed_at=lesson_prog.last_accessed_at,
            resources=resource_dtos,
        )

    # =========================================================================
    # CANONICAL HEARTBEAT ENDPOINT (C06)
    # =========================================================================

    @staticmethod
    def record_lesson_heartbeat(
        db: Session,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
        lesson_slug_or_id: str,
        payload: LessonHeartbeatRequest,
    ) -> LessonHeartbeatResponse:
        """
        Canonical heartbeat handler:
        POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat
        - Enforces active learner entitlement.
        - Upserts LessonProgress with row-level lock (no duplicate progress records).
        - Updates progress_seconds and last_accessed_at.
        - Transitions 'not_started' -> 'in_progress'.
        - NEVER transitions status to 'completed', even if progress_seconds >= duration_seconds.
        """
        programme, enrolment = LearningProgressService.require_active_enrolment(
            db, principal.id, slug_or_id
        )
        _, lesson = LearningProgressService._resolve_published_lesson(
            db, programme.id, lesson_slug_or_id
        )

        prog_progress = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment, programme.id
        )
        now = datetime.now(timezone.utc)
        prog_progress.last_accessed_at = now

        # Cap progress_seconds at lesson.duration_seconds if lesson has a positive duration
        reported_seconds = payload.progress_seconds
        if lesson.duration_seconds is not None and lesson.duration_seconds > 0:
            effective_seconds = min(reported_seconds, lesson.duration_seconds)
        else:
            effective_seconds = reported_seconds

        lesson_prog = db.execute(
            select(LessonProgress)
            .where(
                LessonProgress.enrolment_id == enrolment.id,
                LessonProgress.lesson_id == lesson.id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not lesson_prog:
            lesson_prog = LessonProgress(
                enrolment_id=enrolment.id,
                lesson_id=lesson.id,
                status="in_progress",
                progress_seconds=effective_seconds,
                completed_at=None,
                last_accessed_at=now,
            )
            db.add(lesson_prog)
        else:
            # Never downgrade 'completed' status, and NEVER auto-promote 'in_progress' to 'completed'
            if lesson_prog.status == "not_started":
                lesson_prog.status = "in_progress"
            lesson_prog.progress_seconds = effective_seconds
            lesson_prog.last_accessed_at = now

        db.commit()
        db.refresh(lesson_prog)

        return LessonHeartbeatResponse(
            enrolment_id=enrolment.id,
            lesson_id=lesson.id,
            lesson_slug=lesson.slug,
            status=lesson_prog.status,
            progress_seconds=lesson_prog.progress_seconds,
            is_completed=(lesson_prog.status == "completed"),
            last_accessed_at=lesson_prog.last_accessed_at,
        )

    # =========================================================================
    # DISCRETE LESSON COMPLETION & ATOMIC ROLLUP ENGINE (C06)
    # =========================================================================

    @staticmethod
    def complete_lesson(
        db: Session,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
        lesson_slug_or_id: str,
        payload: Optional[LessonCompleteRequest] = None,
    ) -> LessonCompleteResponse:
        """
        Discrete lesson completion handler:
        POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/complete
        - Acquires pessimistic row locks in strict order:
          1. Enrolment
          2. ProgrammeProgress
          3. ModuleProgress
          4. LessonProgress
        - Marks LessonProgress as 'completed'.
        - Recomputes ModuleProgress and ProgrammeProgress against canonical published lessons.
        - Transitions Enrolment to 'completed' when 100% of published lessons are completed.
        """
        programme, enrolment_unlocked = LearningProgressService.require_active_enrolment(
            db, principal.id, slug_or_id
        )
        module, lesson = LearningProgressService._resolve_published_lesson(
            db, programme.id, lesson_slug_or_id
        )

        # Ensure hierarchy rows exist before acquiring ordered locks
        MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
            db, enrolment_unlocked, programme.id
        )

        # 1. Lock Enrolment
        enrolment = db.execute(
            select(Enrolment).where(Enrolment.id == enrolment_unlocked.id).with_for_update()
        ).scalar_one()

        # 2. Lock ProgrammeProgress
        prog_progress = db.execute(
            select(ProgrammeProgress)
            .where(ProgrammeProgress.enrolment_id == enrolment.id)
            .with_for_update()
        ).scalar_one()

        # 3. Lock ModuleProgress
        mod_progress = db.execute(
            select(ModuleProgress)
            .where(
                ModuleProgress.enrolment_id == enrolment.id,
                ModuleProgress.module_id == module.id,
            )
            .with_for_update()
        ).scalar_one()

        # 4. Lock or create LessonProgress
        lesson_prog = db.execute(
            select(LessonProgress)
            .where(
                LessonProgress.enrolment_id == enrolment.id,
                LessonProgress.lesson_id == lesson.id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        now = datetime.now(timezone.utc)
        target_seconds = (
            payload.progress_seconds
            if (payload and payload.progress_seconds is not None)
            else (lesson.duration_seconds or 0)
        )

        if not lesson_prog:
            lesson_prog = LessonProgress(
                enrolment_id=enrolment.id,
                lesson_id=lesson.id,
                status="completed",
                progress_seconds=target_seconds,
                completed_at=now,
                last_accessed_at=now,
            )
            db.add(lesson_prog)
            db.flush()
        else:
            lesson_prog.status = "completed"
            if lesson_prog.completed_at is None:
                lesson_prog.completed_at = now
            if payload and payload.progress_seconds is not None:
                lesson_prog.progress_seconds = payload.progress_seconds
            elif lesson.duration_seconds and lesson_prog.progress_seconds < lesson.duration_seconds:
                lesson_prog.progress_seconds = lesson.duration_seconds
            lesson_prog.last_accessed_at = now
            db.flush()

        # Recalculate ModuleProgress from canonical published lessons in this module
        mod_total_lessons = db.execute(
            select(func.count(Lesson.id)).where(
                Lesson.module_id == module.id,
                Lesson.is_published.is_(True),
            )
        ).scalar() or 0

        mod_completed_lessons = db.execute(
            select(func.count(LessonProgress.id))
            .join(Lesson, Lesson.id == LessonProgress.lesson_id)
            .where(
                LessonProgress.enrolment_id == enrolment.id,
                Lesson.module_id == module.id,
                Lesson.is_published.is_(True),
                LessonProgress.status == "completed",
            )
        ).scalar() or 0

        mod_progress.total_lessons_count = mod_total_lessons
        mod_progress.completed_lessons_count = mod_completed_lessons
        if mod_total_lessons > 0 and mod_completed_lessons >= mod_total_lessons:
            mod_progress.is_completed = True
            if mod_progress.completed_at is None:
                mod_progress.completed_at = now
        else:
            mod_progress.is_completed = False

        # Recalculate ProgrammeProgress from canonical published lessons across all published modules
        prog_total_lessons = db.execute(
            select(func.count(Lesson.id))
            .join(Module, Module.id == Lesson.module_id)
            .where(
                Module.programme_id == programme.id,
                Module.is_published.is_(True),
                Lesson.is_published.is_(True),
            )
        ).scalar() or 0

        prog_completed_lessons = db.execute(
            select(func.count(LessonProgress.id))
            .join(Lesson, Lesson.id == LessonProgress.lesson_id)
            .join(Module, Module.id == Lesson.module_id)
            .where(
                LessonProgress.enrolment_id == enrolment.id,
                Module.programme_id == programme.id,
                Module.is_published.is_(True),
                Lesson.is_published.is_(True),
                LessonProgress.status == "completed",
            )
        ).scalar() or 0

        prog_progress.total_lessons_count = prog_total_lessons
        prog_progress.completed_lessons_count = prog_completed_lessons
        prog_progress.last_accessed_at = now

        if prog_total_lessons > 0:
            raw_pct = (
                Decimal(prog_completed_lessons) / Decimal(prog_total_lessons) * Decimal("100.00")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            prog_progress.progress_percentage = min(raw_pct, Decimal("100.00"))
        else:
            prog_progress.progress_percentage = Decimal("0.00")

        if prog_total_lessons > 0 and prog_completed_lessons >= prog_total_lessons:
            prog_progress.progress_percentage = Decimal("100.00")
            prog_progress.is_completed = True
            if prog_progress.completed_at is None:
                prog_progress.completed_at = now
            enrolment.status = "completed"
            if enrolment.completed_at is None:
                enrolment.completed_at = now
        else:
            prog_progress.is_completed = False

        db.commit()

        return LessonCompleteResponse(
            enrolment_id=enrolment.id,
            lesson_id=lesson.id,
            lesson_slug=lesson.slug,
            lesson_status=lesson_prog.status,
            completed_at=lesson_prog.completed_at or now,
            module_id=module.id,
            module_completed_lessons_count=mod_progress.completed_lessons_count,
            module_total_lessons_count=mod_progress.total_lessons_count,
            module_is_completed=mod_progress.is_completed,
            programme_completed_lessons_count=prog_progress.completed_lessons_count,
            programme_total_lessons_count=prog_progress.total_lessons_count,
            programme_progress_percentage=prog_progress.progress_percentage,
            programme_is_completed=prog_progress.is_completed,
            enrolment_status=enrolment.status,
        )

    # =========================================================================
    # PROTECTED RESOURCE DOWNLOAD (C03 / C06)
    # =========================================================================

    @staticmethod
    async def get_protected_resource_download_url(
        db: Session,
        storage: StorageProviderProtocol,
        principal: AuthenticatedPrincipal,
        slug_or_id: str,
        resource_id: UUID,
    ) -> ResourceDownloadUrlResponse:
        """
        Generates a short-lived presigned download URL for a resource attached to
        a programme, module, or lesson, strictly enforcing active learner entitlement.
        """
        programme, enrolment = LearningProgressService.require_active_enrolment(
            db, principal.id, slug_or_id
        )

        row = db.execute(
            select(ResourceAttachment, Resource)
            .join(Resource, Resource.id == ResourceAttachment.resource_id)
            .where(
                ResourceAttachment.programme_id == programme.id,
                Resource.id == resource_id,
            )
        ).first()

        if not row:
            raise ResourceNotFoundError("Resource", str(resource_id))

        _, resource = row
        dl = await storage.generate_presigned_download(
            PresignedDownloadRequest(
                storage_ref=resource.storage_ref,
                requester_user_id=principal.id,
                purpose_reason=f"enrolled_resource_download:{enrolment.id}",
            )
        )

        return ResourceDownloadUrlResponse(
            resource_id=resource.id,
            title=resource.title,
            download_url=dl.download_url,
            expires_at=dl.expires_at,
            mime_type=resource.mime_type,
            file_size_bytes=resource.file_size_bytes,
        )

    # =========================================================================
    # PROGRESS DENOMINATOR RECONCILER (C06)
    # =========================================================================

    @staticmethod
    def reconcile_programme_progress(
        db: Session,
        programme_id: UUID,
    ) -> ProgressReconcileResponse:
        """
        Recalculates total_lessons_count, completed_lessons_count, and progress_percentage
        across all active/completed enrolments of a programme after curriculum updates.
        """
        programme = db.get(Programme, programme_id)
        if not programme:
            raise ResourceNotFoundError("Programme", str(programme_id))

        prog_total_lessons = db.execute(
            select(func.count(Lesson.id))
            .join(Module, Module.id == Lesson.module_id)
            .where(
                Module.programme_id == programme.id,
                Module.is_published.is_(True),
                Lesson.is_published.is_(True),
            )
        ).scalar() or 0

        enrolments = list(
            db.execute(
                select(Enrolment).where(
                    Enrolment.programme_id == programme.id,
                    Enrolment.status.in_(["active", "completed"]),
                )
            ).scalars().all()
        )

        reconciled_count = 0
        for enr in enrolments:
            prog_prog = MarketplaceEnrolmentService.ensure_progress_hierarchy_initialized(
                db, enr, programme.id
            )
            prog_completed = db.execute(
                select(func.count(LessonProgress.id))
                .join(Lesson, Lesson.id == LessonProgress.lesson_id)
                .join(Module, Module.id == Lesson.module_id)
                .where(
                    LessonProgress.enrolment_id == enr.id,
                    Module.programme_id == programme.id,
                    Module.is_published.is_(True),
                    Lesson.is_published.is_(True),
                    LessonProgress.status == "completed",
                )
            ).scalar() or 0

            prog_prog.total_lessons_count = prog_total_lessons
            prog_prog.completed_lessons_count = prog_completed
            if prog_total_lessons > 0:
                pct = (
                    Decimal(prog_completed) / Decimal(prog_total_lessons) * Decimal("100.00")
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                prog_prog.progress_percentage = min(pct, Decimal("100.00"))
                prog_prog.is_completed = prog_completed >= prog_total_lessons
            else:
                prog_prog.progress_percentage = Decimal("0.00")
                prog_prog.is_completed = False
            reconciled_count += 1

        db.commit()
        return ProgressReconcileResponse(
            programme_id=programme.id,
            total_published_lessons=prog_total_lessons,
            reconciled_enrolments_count=reconciled_count,
        )
