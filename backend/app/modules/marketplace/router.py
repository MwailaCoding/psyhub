"""FastAPI Routers for Group C — Programme Marketplace, Content Authoring, Enrolment & Learning Progress."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    get_current_principal,
    get_optional_principal,
    require_active_principal,
    require_roles,
)
from backend.app.api.dependencies.database import get_db
from backend.app.api.dependencies.storage import get_storage_provider
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.response import (
    PaginatedResponse,
    PaginationMeta,
    ResponseMeta,
)
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.core.exceptions import ResourceNotFoundError
from backend.app.modules.marketplace.author_service import MarketplaceAuthorService
from backend.app.modules.marketplace.enrolment_service import MarketplaceEnrolmentService
from backend.app.modules.marketplace.progress_service import LearningProgressService
from backend.app.modules.marketplace.schemas import (
    AuthorSyllabusResponse,
    CheckoutInitRequest,
    CheckoutInitResponse,
    EnrolmentActionResponse,
    EntitlementCheckResponse,
    LearnerDashboardResponse,
    LearnerEnrolmentItemDTO,
    LearnerLessonDetailDTO,
    LearnerSyllabusResponse,
    LessonAuthorResponse,
    LessonCompleteRequest,
    LessonCompleteResponse,
    LessonCreateRequest,
    LessonHeartbeatRequest,
    LessonHeartbeatResponse,
    LessonReorderRequest,
    LessonUpdateRequest,
    ModerationStatusEventPayload,
    ModuleAuthorResponse,
    ModuleCreateRequest,
    ModuleReorderRequest,
    ModuleUpdateRequest,
    PaymentAllocationEventPayload,
    PaymentRefundEventPayload,
    PreviewLessonDetailDTO,
    PriceHistoryItemDTO,
    ProgrammeAuthorResponse,
    ProgrammeCreateRequest,
    ProgrammeUpdateRequest,
    ProgressReconcileResponse,
    PublicationActionRequest,
    PublicationHistoryItemDTO,
    PublicationStateResponse,
    PublicProgrammeDetailDTO,
    PublicProgrammeSummaryDTO,
    ResourceAttachmentResponse,
    ResourceConfirmUploadRequest,
    ResourceDownloadUrlResponse,
    ResourceUploadUrlRequest,
    ResourceUploadUrlResponse,
)
from psychhub_db.models.marketplace import Module

# 1. Authoring Router (/api/v1/author/programmes)
author_router = APIRouter(
    prefix="/author/programmes",
    tags=["Marketplace Authoring & Content Management (C01-C04)"],
)

# 2. Public Catalogue & Enrolment Router (/api/v1/programmes)
public_programmes_router = APIRouter(
    prefix="/programmes",
    tags=["Public Programme Marketplace & Enrolment (C05)"],
)

# 3. Learner Progress & Heartbeat Router (/api/v1/learner)
learner_router = APIRouter(
    prefix="/learner",
    tags=["Learner Progress & Heartbeat (C06)"],
)

# 4. Internal Cross-Group Event & Moderation Router (/api/v1/internal/marketplace)
internal_marketplace_router = APIRouter(
    prefix="/internal/marketplace",
    tags=["Marketplace Internal Events & Moderation (C04/C05)"],
)

# 5. Cross-Module Workflow Alias Router (/api/v1)
workflow_alias_router = APIRouter(
    tags=["Marketplace Cross-Module Aliases"],
)


# =============================================================================
# C01: AUTHOR PROGRAMME MANAGEMENT ENDPOINTS
# =============================================================================

@author_router.post(
    "",
    response_model=ProgrammeAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new draft programme (Authorized Professional only)",
)
def create_author_programme(
    payload: ProgrammeCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    prog = MarketplaceAuthorService.create_programme(db, principal, payload)
    return ProgrammeAuthorResponse.model_validate(prog)


@author_router.get(
    "",
    response_model=List[ProgrammeAuthorResponse],
    status_code=status.HTTP_200_OK,
    summary="List programmes owned by the authenticated professional",
)
def list_author_programmes(
    publication_status: Optional[str] = Query(None),
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    programmes = MarketplaceAuthorService.list_author_programmes(
        db, principal, publication_status=publication_status
    )
    return [ProgrammeAuthorResponse.model_validate(p) for p in programmes]


@author_router.get(
    "/{programme_id}",
    response_model=AuthorSyllabusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full programme syllabus, modules, lessons, and attachments for author",
)
def get_author_programme_syllabus(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return MarketplaceAuthorService.get_author_syllabus(db, principal, programme_id)


@author_router.put(
    "/{programme_id}",
    response_model=ProgrammeAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Update programme metadata and pricing",
)
@author_router.patch(
    "/{programme_id}",
    response_model=ProgrammeAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update programme metadata and pricing",
)
def update_author_programme(
    programme_id: UUID,
    payload: ProgrammeUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    prog = MarketplaceAuthorService.update_programme(db, principal, programme_id, payload)
    return ProgrammeAuthorResponse.model_validate(prog)


@author_router.delete(
    "/{programme_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a draft programme without enrolments",
)
def delete_author_programme(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    MarketplaceAuthorService.delete_draft_programme(db, principal, programme_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@author_router.get(
    "/{programme_id}/price-history",
    response_model=List[PriceHistoryItemDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve price audit history for programme",
)
def get_programme_price_history(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    items = MarketplaceAuthorService.get_price_history(db, principal, programme_id)
    return [PriceHistoryItemDTO.model_validate(i) for i in items]


@author_router.get(
    "/{programme_id}/publication-history",
    response_model=List[PublicationHistoryItemDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve publication state transition history for programme",
)
def get_programme_publication_history(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    items = MarketplaceAuthorService.get_publication_history(db, principal, programme_id)
    return [PublicationHistoryItemDTO.model_validate(i) for i in items]


# =============================================================================
# C02: MODULES, LESSONS & CONTENT STRUCTURE ENDPOINTS
# =============================================================================

@author_router.post(
    "/{programme_id}/modules",
    response_model=ModuleAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new module in a programme",
)
def create_programme_module(
    programme_id: UUID,
    payload: ModuleCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    mod = MarketplaceAuthorService.create_module(db, principal, programme_id, payload)
    return ModuleAuthorResponse(
        id=mod.id,
        programme_id=mod.programme_id,
        title=mod.title,
        description=mod.description,
        display_order=mod.display_order,
        is_published=mod.is_published,
        created_at=mod.created_at,
        updated_at=mod.updated_at,
        lessons=[],
        resources=[],
    )


@author_router.put(
    "/{programme_id}/modules/reorder",
    response_model=List[ModuleAuthorResponse],
    status_code=status.HTTP_200_OK,
    summary="Atomically reorder modules using negative-offset two-phase update",
)
def reorder_programme_modules(
    programme_id: UUID,
    payload: ModuleReorderRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    modules = MarketplaceAuthorService.reorder_modules(db, principal, programme_id, payload)
    return [
        ModuleAuthorResponse(
            id=m.id,
            programme_id=m.programme_id,
            title=m.title,
            description=m.description,
            display_order=m.display_order,
            is_published=m.is_published,
            created_at=m.created_at,
            updated_at=m.updated_at,
            lessons=[],
            resources=[],
        )
        for m in modules
    ]


@author_router.put(
    "/{programme_id}/modules/{module_id}",
    response_model=ModuleAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Update module details",
)
@author_router.patch(
    "/{programme_id}/modules/{module_id}",
    response_model=ModuleAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update module details",
)
def update_programme_module(
    programme_id: UUID,
    module_id: UUID,
    payload: ModuleUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    mod = MarketplaceAuthorService.update_module(
        db, principal, programme_id, module_id, payload
    )
    return ModuleAuthorResponse(
        id=mod.id,
        programme_id=mod.programme_id,
        title=mod.title,
        description=mod.description,
        display_order=mod.display_order,
        is_published=mod.is_published,
        created_at=mod.created_at,
        updated_at=mod.updated_at,
        lessons=[],
        resources=[],
    )


@author_router.delete(
    "/{programme_id}/modules/{module_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a module and re-normalize module display_order",
)
def delete_programme_module(
    programme_id: UUID,
    module_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    MarketplaceAuthorService.delete_module(db, principal, programme_id, module_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@author_router.post(
    "/{programme_id}/modules/{module_id}/lessons",
    response_model=LessonAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new lesson inside a module",
)
def create_module_lesson(
    programme_id: UUID,
    module_id: UUID,
    payload: LessonCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    les = MarketplaceAuthorService.create_lesson(
        db, principal, programme_id, module_id, payload
    )
    return LessonAuthorResponse(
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
        resources=[],
    )


@author_router.put(
    "/{programme_id}/modules/{module_id}/lessons/reorder",
    response_model=List[LessonAuthorResponse],
    status_code=status.HTTP_200_OK,
    summary="Atomically reorder lessons in a module using negative-offset two-phase update",
)
def reorder_module_lessons(
    programme_id: UUID,
    module_id: UUID,
    payload: LessonReorderRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    lessons = MarketplaceAuthorService.reorder_lessons(
        db, principal, programme_id, module_id, payload
    )
    return [
        LessonAuthorResponse(
            id=l.id,
            module_id=l.module_id,
            title=l.title,
            slug=l.slug,
            content_type=l.content_type,
            body_content=l.body_content,
            media_storage_ref=l.media_storage_ref,
            duration_seconds=l.duration_seconds,
            display_order=l.display_order,
            is_preview=l.is_preview,
            is_published=l.is_published,
            created_at=l.created_at,
            updated_at=l.updated_at,
            resources=[],
        )
        for l in lessons
    ]


@author_router.put(
    "/{programme_id}/modules/{module_id}/lessons/{lesson_id}",
    response_model=LessonAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Update lesson details",
)
@author_router.patch(
    "/{programme_id}/modules/{module_id}/lessons/{lesson_id}",
    response_model=LessonAuthorResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update lesson details",
)
def update_module_lesson(
    programme_id: UUID,
    module_id: UUID,
    lesson_id: UUID,
    payload: LessonUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    les = MarketplaceAuthorService.update_lesson(
        db, principal, programme_id, module_id, lesson_id, payload
    )
    return LessonAuthorResponse(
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
        resources=[],
    )


@author_router.delete(
    "/{programme_id}/modules/{module_id}/lessons/{lesson_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a lesson without learner progress and re-normalize lesson display_order",
)
def delete_module_lesson(
    programme_id: UUID,
    module_id: UUID,
    lesson_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    MarketplaceAuthorService.delete_lesson(
        db, principal, programme_id, module_id, lesson_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# =============================================================================
# C03: LEARNING RESOURCES & STORAGE ENDPOINTS
# =============================================================================

@author_router.post(
    "/{programme_id}/resources/upload-url",
    response_model=ResourceUploadUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate 15-minute presigned R2 upload URL for a programme/module/lesson resource",
)
async def generate_resource_upload_url(
    programme_id: UUID,
    payload: ResourceUploadUrlRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    return await MarketplaceAuthorService.generate_resource_upload_url(
        db=db,
        storage=storage,
        principal=principal,
        programme_id=programme_id,
        payload=payload,
    )


@author_router.post(
    "/{programme_id}/resources/confirm",
    response_model=ResourceAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Confirm uploaded R2 resource and attach to programme, module, or lesson",
)
@author_router.post(
    "/{programme_id}/resources",
    response_model=ResourceAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Confirm uploaded R2 resource and attach to programme, module, or lesson",
)
async def confirm_resource_upload(
    programme_id: UUID,
    payload: ResourceConfirmUploadRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    return await MarketplaceAuthorService.confirm_resource_upload(
        db=db,
        storage=storage,
        principal=principal,
        programme_id=programme_id,
        payload=payload,
    )


@author_router.delete(
    "/{programme_id}/resources/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove resource attachment and delete unreferenced R2 object",
)
async def delete_resource_attachment(
    programme_id: UUID,
    attachment_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    await MarketplaceAuthorService.delete_resource_attachment(
        db=db,
        storage=storage,
        principal=principal,
        programme_id=programme_id,
        attachment_id=attachment_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# =============================================================================
# C04: PUBLISHING, REVISIONS & LIFECYCLE ENDPOINTS
# =============================================================================

@author_router.post(
    "/{programme_id}/publish",
    response_model=PublicationStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Validate pre-publication readiness gates and publish programme",
)
def publish_author_programme(
    programme_id: UUID,
    payload: Optional[PublicationActionRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return MarketplaceAuthorService.publish_programme(
        db=db,
        principal=principal,
        programme_id=programme_id,
        reason=payload.reason if payload else None,
    )


@author_router.post(
    "/{programme_id}/unpublish",
    response_model=PublicationStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Revert programme to draft (only if zero enrolled learners)",
)
def unpublish_author_programme(
    programme_id: UUID,
    payload: Optional[PublicationActionRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return MarketplaceAuthorService.unpublish_programme(
        db=db,
        principal=principal,
        programme_id=programme_id,
        reason=payload.reason if payload else None,
    )


@author_router.post(
    "/{programme_id}/archive",
    response_model=PublicationStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Archive programme (delists from catalogue while preserving active learner access)",
)
def archive_author_programme(
    programme_id: UUID,
    payload: Optional[PublicationActionRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return MarketplaceAuthorService.archive_programme(
        db=db,
        principal=principal,
        programme_id=programme_id,
        reason=payload.reason if payload else None,
    )


@author_router.post(
    "/{programme_id}/reconcile-progress",
    response_model=ProgressReconcileResponse,
    status_code=status.HTTP_200_OK,
    summary="Reconcile learner progress denominators after curriculum additions",
)
def reconcile_author_programme_progress(
    programme_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    MarketplaceAuthorService.get_owned_programme(
        db, programme_id, principal, require_active_auth=False
    )
    return LearningProgressService.reconcile_programme_progress(db, programme_id)


# =============================================================================
# C05: PUBLIC CATALOGUE, ENTITLEMENT, ENROLMENT & CHECKOUT ENDPOINTS
# =============================================================================

@public_programmes_router.get(
    "",
    response_model=PaginatedResponse[PublicProgrammeSummaryDTO],
    status_code=status.HTTP_200_OK,
    summary="Search and browse published programmes in the public marketplace",
)
def list_public_programmes(
    query: Optional[str] = Query(None),
    pricing_type: Optional[str] = Query(None),
    difficulty_level: Optional[str] = Query(None),
    min_price: Optional[Decimal] = Query(None, ge=0),
    max_price: Optional[Decimal] = Query(None, ge=0),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = MarketplaceEnrolmentService.list_public_programmes(
        db=db,
        query=query,
        pricing_type=pricing_type,
        difficulty_level=difficulty_level,
        min_price=min_price,
        max_price=max_price,
        page=page,
        limit=limit,
    )
    total_pages = (total + limit - 1) // limit if total > 0 else 0

    return PaginatedResponse(
        meta=ResponseMeta(status_code=200),
        pagination=PaginationMeta(
            page=page,
            page_size=limit,
            total_items=total,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        ),
        items=items,
    )


@public_programmes_router.get(
    "/{slug}",
    response_model=PublicProgrammeDetailDTO,
    status_code=status.HTTP_200_OK,
    summary="Get public programme detail and syllabus outline (non-preview content masked)",
)
def get_public_programme_detail(
    slug: str,
    db: Session = Depends(get_db),
):
    return MarketplaceEnrolmentService.get_public_programme_detail(db, slug)


@public_programmes_router.get(
    "/{slug}/lessons/{lesson_slug}/preview",
    response_model=PreviewLessonDetailDTO,
    status_code=status.HTTP_200_OK,
    summary="View free preview lesson content",
)
async def get_public_preview_lesson(
    slug: str,
    lesson_slug: str,
    principal: Optional[AuthenticatedPrincipal] = Depends(get_optional_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    return await MarketplaceEnrolmentService.get_public_preview_lesson(
        db=db,
        storage=storage,
        slug_or_id=slug,
        lesson_slug=lesson_slug,
        requester_user_id=principal.id if principal else None,
    )


@public_programmes_router.get(
    "/{slug}/access",
    response_model=EntitlementCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Check whether caller is entitled to access full programme content",
)
def check_programme_access(
    slug: str,
    principal: Optional[AuthenticatedPrincipal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    return MarketplaceEnrolmentService.check_programme_entitlement(db, principal, slug)


@public_programmes_router.post(
    "/{slug}/enroll",
    response_model=EnrolmentActionResponse,
    summary="Enrol in a free programme (idempotent)",
)
def enroll_in_free_programme(
    slug: str,
    response: Response,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    result, created_new = MarketplaceEnrolmentService.enroll_in_free_programme(
        db, principal, slug
    )
    response.status_code = status.HTTP_201_CREATED if created_new else status.HTTP_200_OK
    return result


@public_programmes_router.post(
    "/{slug}/checkout",
    response_model=CheckoutInitResponse,
    summary="Initiate paid programme checkout and create pending FinancialObligation",
)
def checkout_paid_programme(
    slug: str,
    response: Response,
    payload: Optional[CheckoutInitRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    result, http_status = MarketplaceEnrolmentService.initiate_paid_programme_checkout(
        db, principal, slug, payload
    )
    response.status_code = http_status
    return result


# =============================================================================
# C06: LEARNER PROGRESS, HEARTBEAT & COMPLETION ENDPOINTS
# =============================================================================

@learner_router.get(
    "/enrolments",
    response_model=List[LearnerEnrolmentItemDTO],
    status_code=status.HTTP_200_OK,
    summary="List authenticated learner's programme enrolments and progress summaries",
)
def list_learner_enrolments(
    status_filter: Optional[str] = Query(None, alias="status"),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return LearningProgressService.list_learner_enrolments(
        db, principal, status_filter=status_filter
    )


@learner_router.get(
    "/dashboard",
    response_model=LearnerDashboardResponse,
    status_code=status.HTTP_200_OK,
    summary="Get learner dashboard summary across all enrolled programmes",
)
def get_learner_dashboard(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return LearningProgressService.get_learner_dashboard(db, principal)


@learner_router.get(
    "/programmes/{slug}",
    response_model=LearnerSyllabusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get full enrolled programme syllabus with module and lesson progress",
)
def get_learner_programme_syllabus(
    slug: str,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return LearningProgressService.get_learner_programme_syllabus(db, principal, slug)


@learner_router.get(
    "/programmes/{slug}/lessons/{lesson_slug}",
    response_model=LearnerLessonDetailDTO,
    status_code=status.HTTP_200_OK,
    summary="View lesson content and media stream URL (marks in_progress, never completed)",
)
async def view_learner_lesson(
    slug: str,
    lesson_slug: str,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    return await LearningProgressService.view_lesson_content(
        db=db,
        storage=storage,
        principal=principal,
        slug_or_id=slug,
        lesson_slug_or_id=lesson_slug,
    )


@learner_router.post(
    "/programmes/{slug}/lessons/{lesson_slug}/heartbeat",
    response_model=LessonHeartbeatResponse,
    status_code=status.HTTP_200_OK,
    summary="Canonical lesson heartbeat endpoint (updates playback position, never marks completed)",
)
def post_lesson_heartbeat(
    slug: str,
    lesson_slug: str,
    payload: LessonHeartbeatRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return LearningProgressService.record_lesson_heartbeat(
        db=db,
        principal=principal,
        slug_or_id=slug,
        lesson_slug_or_id=lesson_slug,
        payload=payload,
    )


@learner_router.post(
    "/programmes/{slug}/lessons/{lesson_slug}/complete",
    response_model=LessonCompleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Discrete lesson completion endpoint with atomic module and programme progress rollups",
)
def post_lesson_complete(
    slug: str,
    lesson_slug: str,
    payload: Optional[LessonCompleteRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return LearningProgressService.complete_lesson(
        db=db,
        principal=principal,
        slug_or_id=slug,
        lesson_slug_or_id=lesson_slug,
        payload=payload,
    )


@learner_router.get(
    "/programmes/{slug}/resources/{resource_id}/download",
    response_model=ResourceDownloadUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate short-lived presigned download URL for a protected programme resource",
)
async def download_protected_resource(
    slug: str,
    resource_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
    db: Session = Depends(get_db),
):
    return await LearningProgressService.get_protected_resource_download_url(
        db=db,
        storage=storage,
        principal=principal,
        slug_or_id=slug,
        resource_id=resource_id,
    )


# =============================================================================
# INTERNAL CROSS-GROUP EVENT & MODERATION ENDPOINTS (GROUP E & GROUP F)
# =============================================================================

@internal_marketplace_router.post(
    "/events/payment-allocated",
    response_model=EnrolmentActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Authoritative Group E payment allocation fulfilment consumer (idempotent)",
)
def handle_payment_allocated_event(
    payload: PaymentAllocationEventPayload,
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["finance_manager", "financial_controller", "admin"])
    ),
    db: Session = Depends(get_db),
):
    return MarketplaceEnrolmentService.process_payment_allocation_event(db, payload)


@internal_marketplace_router.post(
    "/events/payment-refunded",
    response_model=EnrolmentActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Authoritative Group E payment refund revocation consumer",
)
def handle_payment_refunded_event(
    payload: PaymentRefundEventPayload,
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["finance_manager", "financial_controller", "admin"])
    ),
    db: Session = Depends(get_db),
):
    return MarketplaceEnrolmentService.process_payment_refund_event(db, payload)


@internal_marketplace_router.post(
    "/moderation/action",
    response_model=PublicationStateResponse,
    status_code=status.HTTP_200_OK,
    summary="Moderation suspension / reinstatement action handler (Admin/Moderator/Compliance)",
)
def handle_moderation_action_endpoint(
    payload: ModerationStatusEventPayload,
    principal: AuthenticatedPrincipal = Depends(
        require_roles(["moderator", "compliance_officer", "clinical_director", "platform_admin", "super_admin"])
    ),
    db: Session = Depends(get_db),
):
    if not payload.actor_user_id:
        payload.actor_user_id = principal.id
    return MarketplaceAuthorService.handle_moderation_action(db, payload)


# =============================================================================
# WF-04 & WF-05 CROSS-MODULE WORKFLOW COMPATIBILITY ALIASES
# =============================================================================

@public_programmes_router.post(
    "",
    response_model=ProgrammeAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_programme_alias(
    payload: ProgrammeCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    prog = MarketplaceAuthorService.create_programme(db, principal, payload)
    return ProgrammeAuthorResponse.model_validate(prog)


@public_programmes_router.post(
    "/{programme_id}/modules",
    response_model=ModuleAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_module_alias(
    programme_id: UUID,
    payload: ModuleCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return create_programme_module(programme_id, payload, principal, db)


@workflow_alias_router.post(
    "/modules/{module_id}/lessons",
    response_model=LessonAuthorResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_lesson_by_module_alias(
    module_id: UUID,
    payload: LessonCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    mod = db.get(Module, module_id)
    if not mod:
        raise ResourceNotFoundError("Module", str(module_id))
    return create_module_lesson(mod.programme_id, module_id, payload, principal, db)


@public_programmes_router.post(
    "/{programme_id}/publish",
    response_model=PublicationStateResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def publish_programme_alias(
    programme_id: UUID,
    payload: Optional[PublicationActionRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_roles(["professional"])),
    db: Session = Depends(get_db),
):
    return publish_author_programme(programme_id, payload, principal, db)


@workflow_alias_router.post(
    "/marketplace/programmes/{slug}/checkout",
    response_model=CheckoutInitResponse,
    include_in_schema=False,
)
def marketplace_checkout_alias(
    slug: str,
    response: Response,
    payload: Optional[CheckoutInitRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    return checkout_paid_programme(slug, response, payload, principal, db)
