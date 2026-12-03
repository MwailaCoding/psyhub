"""Pydantic v2 Schemas for Group C (Marketplace, Content Authoring, Enrolment & Learning Progress)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# =============================================================================
# ENUMS & CONSTANTS
# =============================================================================

class PricingTypeEnum(str, Enum):
    FREE = "free"
    PAID = "paid"


class DifficultyLevelEnum(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    ALL_LEVELS = "all_levels"


class PublicationStatusEnum(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"
    SUSPENDED = "suspended"


class LessonContentTypeEnum(str, Enum):
    VIDEO = "video"
    ARTICLE = "article"
    AUDIO = "audio"
    PDF = "pdf"
    WORKSHEET = "worksheet"
    SLIDE = "slide"
    TEXT = "text"
    NOTE = "note"
    DOWNLOAD = "download"
    EXTERNAL_RESOURCE = "external_resource"


class ResourceTypeEnum(str, Enum):
    PDF = "pdf"
    WORKSHEET = "worksheet"
    AUDIO = "audio"
    VIDEO = "video"
    SLIDE = "slide"
    DOCUMENT = "document"
    IMAGE = "image"
    OTHER = "other"


class AttachableTypeEnum(str, Enum):
    PROGRAMME = "programme"
    MODULE = "module"
    LESSON = "lesson"


class EnrolmentStatusEnum(str, Enum):
    PENDING_PAYMENT = "pending_payment"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    REVOKED = "revoked"


class LessonProgressStatusEnum(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


ALLOWED_CONTENT_TYPES = {e.value for e in LessonContentTypeEnum}
PROHIBITED_ASSESSMENT_TYPES = {"quiz", "exam", "test", "assessment", "certificate"}

ALLOWED_RESOURCE_MIME_TYPES: Dict[str, int] = {
    "application/pdf": 50 * 1024 * 1024,  # 50 MB
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": 50 * 1024 * 1024,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": 100 * 1024 * 1024,
    "audio/mpeg": 200 * 1024 * 1024,  # 200 MB
    "audio/mp4": 200 * 1024 * 1024,
    "audio/wav": 200 * 1024 * 1024,
    "video/mp4": 500 * 1024 * 1024,  # 500 MB
    "video/webm": 500 * 1024 * 1024,
    "image/png": 20 * 1024 * 1024,  # 20 MB
    "image/jpeg": 20 * 1024 * 1024,
    "image/webp": 20 * 1024 * 1024,
}


# =============================================================================
# C01: PROGRAMME CREATION & MANAGEMENT SCHEMAS
# =============================================================================

class ProgrammeCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    slug: Optional[str] = Field(None, min_length=3, max_length=255)
    summary: Optional[str] = Field(None, max_length=2000)
    description: Optional[str] = None
    pricing_type: PricingTypeEnum = PricingTypeEnum.FREE
    price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    difficulty_level: Optional[str] = Field(default="all_levels", max_length=50)

    @model_validator(mode="after")
    def validate_pricing_rules(self) -> "ProgrammeCreateRequest":
        if self.pricing_type == PricingTypeEnum.FREE and self.price != Decimal("0.00"):
            raise ValueError("Free programmes must have a price of 0.00.")
        if self.pricing_type == PricingTypeEnum.PAID and self.price <= Decimal("0.00"):
            raise ValueError("Paid programmes must have a price strictly greater than 0.00.")
        self.currency = self.currency.upper()
        return self


class ProgrammeUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    slug: Optional[str] = Field(None, min_length=3, max_length=255)
    summary: Optional[str] = Field(None, max_length=2000)
    description: Optional[str] = None
    pricing_type: Optional[PricingTypeEnum] = None
    price: Optional[Decimal] = Field(None, ge=Decimal("0.00"), max_digits=12, decimal_places=2)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    difficulty_level: Optional[str] = Field(None, max_length=50)


class ProgrammeAuthorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    creator_profile_id: UUID
    slug: str
    title: str
    summary: Optional[str] = None
    description: Optional[str] = None
    pricing_type: str
    price: Decimal
    currency: str
    difficulty_level: Optional[str] = None
    publication_status: str
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class PriceHistoryItemDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    programme_id: UUID
    price: Decimal
    currency: str
    effective_from: datetime
    effective_to: Optional[datetime] = None
    changed_by_user_id: Optional[UUID] = None


# =============================================================================
# C02: MODULES, LESSONS & CONTENT STRUCTURE SCHEMAS
# =============================================================================

class ModuleCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = None
    display_order: Optional[int] = Field(None, ge=1)
    is_published: bool = True


class ModuleUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=255)
    description: Optional[str] = None
    is_published: Optional[bool] = None


class OrderItemSpec(BaseModel):
    id: UUID
    display_order: int = Field(..., ge=1)


class ModuleReorderRequest(BaseModel):
    module_ids: Optional[List[UUID]] = None
    orders: Optional[List[OrderItemSpec]] = None

    @model_validator(mode="after")
    def validate_reorder_input(self) -> "ModuleReorderRequest":
        if not self.module_ids and not self.orders:
            raise ValueError("Provide either 'module_ids' (ordered list of UUIDs) or 'orders' (list of {id, display_order}).")
        return self


class LessonCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    slug: Optional[str] = Field(None, min_length=2, max_length=255)
    content_type: str = Field(..., max_length=50)
    body_content: Optional[str] = None
    media_storage_ref: Optional[str] = Field(None, max_length=1024)
    duration_seconds: Optional[int] = Field(None, ge=0)
    display_order: Optional[int] = Field(None, ge=1)
    is_preview: bool = False
    is_published: bool = True

    @field_validator("content_type")
    @classmethod
    def validate_content_type(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized in PROHIBITED_ASSESSMENT_TYPES:
            raise ValueError(
                f"Content type '{v}' is prohibited in Batch 1. Quizzes, exams, and certificates are out of scope."
            )
        if normalized not in ALLOWED_CONTENT_TYPES:
            raise ValueError(f"Unsupported content_type '{v}'. Allowed: {sorted(ALLOWED_CONTENT_TYPES)}")
        return normalized


class LessonUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=255)
    slug: Optional[str] = Field(None, min_length=2, max_length=255)
    content_type: Optional[str] = Field(None, max_length=50)
    body_content: Optional[str] = None
    media_storage_ref: Optional[str] = Field(None, max_length=1024)
    duration_seconds: Optional[int] = Field(None, ge=0)
    is_preview: Optional[bool] = None
    is_published: Optional[bool] = None

    @field_validator("content_type")
    @classmethod
    def validate_content_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        normalized = v.strip().lower()
        if normalized in PROHIBITED_ASSESSMENT_TYPES:
            raise ValueError(
                f"Content type '{v}' is prohibited in Batch 1. Quizzes, exams, and certificates are out of scope."
            )
        if normalized not in ALLOWED_CONTENT_TYPES:
            raise ValueError(f"Unsupported content_type '{v}'. Allowed: {sorted(ALLOWED_CONTENT_TYPES)}")
        return normalized


class LessonReorderRequest(BaseModel):
    lesson_ids: Optional[List[UUID]] = None
    orders: Optional[List[OrderItemSpec]] = None

    @model_validator(mode="after")
    def validate_reorder_input(self) -> "LessonReorderRequest":
        if not self.lesson_ids and not self.orders:
            raise ValueError("Provide either 'lesson_ids' (ordered list of UUIDs) or 'orders' (list of {id, display_order}).")
        return self


class ResourceAttachmentResponse(BaseModel):
    id: UUID
    resource_id: UUID
    programme_id: UUID
    attachable_type: str
    attachable_id: UUID
    display_order: int
    title: str
    description: Optional[str] = None
    resource_type: str
    storage_ref: str
    file_size_bytes: Optional[int] = None
    mime_type: Optional[str] = None
    created_at: datetime


class LessonAuthorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    module_id: UUID
    title: str
    slug: str
    content_type: str
    body_content: Optional[str] = None
    media_storage_ref: Optional[str] = None
    duration_seconds: Optional[int] = None
    display_order: int
    is_preview: bool
    is_published: bool
    created_at: datetime
    updated_at: datetime
    resources: List[ResourceAttachmentResponse] = Field(default_factory=list)


class ModuleAuthorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    programme_id: UUID
    title: str
    description: Optional[str] = None
    display_order: int
    is_published: bool
    created_at: datetime
    updated_at: datetime
    lessons: List[LessonAuthorResponse] = Field(default_factory=list)
    resources: List[ResourceAttachmentResponse] = Field(default_factory=list)


class AuthorSyllabusResponse(BaseModel):
    programme: ProgrammeAuthorResponse
    modules: List[ModuleAuthorResponse] = Field(default_factory=list)
    programme_resources: List[ResourceAttachmentResponse] = Field(default_factory=list)


# =============================================================================
# C03: LEARNING RESOURCES & STORAGE SCHEMAS
# =============================================================================

class ResourceUploadUrlRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=120)
    file_size_bytes: int = Field(..., ge=1, le=524_288_000)
    sha256_checksum: Optional[str] = Field(
        default="0" * 64,
        min_length=64,
        max_length=64,
        description="Hex-encoded SHA-256 checksum",
    )


class ResourceUploadUrlResponse(BaseModel):
    storage_ref: str
    upload_url: str
    required_headers: Dict[str, str] = Field(default_factory=dict)
    expires_at: datetime
    max_size_bytes: int


class ResourceConfirmUploadRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    resource_type: str = Field(default="pdf", max_length=50)
    storage_ref: str = Field(..., min_length=3, max_length=1024)
    file_size_bytes: int = Field(..., ge=1, le=524_288_000)
    mime_type: str = Field(..., min_length=3, max_length=120)
    attachable_type: AttachableTypeEnum = AttachableTypeEnum.LESSON
    attachable_id: UUID
    display_order: int = Field(default=1, ge=1)


# =============================================================================
# C04: PUBLISHING, REVISIONS & MODERATION SCHEMAS
# =============================================================================

class PublicationActionRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=1000)


class PublicationHistoryItemDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    programme_id: UUID
    old_status: Optional[str] = None
    new_status: str
    reason: Optional[str] = None
    changed_by_user_id: Optional[UUID] = None
    changed_at: datetime


class PublicationStateResponse(BaseModel):
    programme_id: UUID
    slug: str
    old_status: str
    new_status: str
    published_at: Optional[datetime] = None
    reason: Optional[str] = None
    message: str


class ModerationStatusEventPayload(BaseModel):
    programme_id: UUID
    action: str = Field(..., description="'suspend', 'reinstate', or 'archive'")
    reason: str = Field(..., min_length=3, max_length=1000)
    actor_user_id: Optional[UUID] = None


# =============================================================================
# C05: PUBLIC DISCOVERY, ENROLMENT, ENTITLEMENT & CHECKOUT SCHEMAS
# =============================================================================

class PublicCreatorSummaryDTO(BaseModel):
    profile_id: UUID
    professional_title: Optional[str] = None
    headline: Optional[str] = None


class PublicProgrammeSummaryDTO(BaseModel):
    id: UUID
    slug: str
    title: str
    summary: Optional[str] = None
    pricing_type: str
    price: Decimal
    currency: str
    difficulty_level: Optional[str] = None
    publication_status: str
    published_at: Optional[datetime] = None
    modules_count: int = 0
    lessons_count: int = 0
    creator: PublicCreatorSummaryDTO


class PublicSyllabusLessonDTO(BaseModel):
    id: UUID
    slug: str
    title: str
    content_type: str
    duration_seconds: Optional[int] = None
    display_order: int
    is_preview: bool
    # Non-preview lessons NEVER expose body_content or media_storage_ref in public syllabus


class PublicSyllabusModuleDTO(BaseModel):
    id: UUID
    title: str
    description: Optional[str] = None
    display_order: int
    lessons: List[PublicSyllabusLessonDTO] = Field(default_factory=list)


class PublicProgrammeDetailDTO(BaseModel):
    id: UUID
    slug: str
    title: str
    summary: Optional[str] = None
    description: Optional[str] = None
    pricing_type: str
    price: Decimal
    currency: str
    difficulty_level: Optional[str] = None
    publication_status: str
    published_at: Optional[datetime] = None
    creator: PublicCreatorSummaryDTO
    modules: List[PublicSyllabusModuleDTO] = Field(default_factory=list)


class PreviewLessonDetailDTO(BaseModel):
    id: UUID
    module_id: UUID
    programme_slug: str
    slug: str
    title: str
    content_type: str
    body_content: Optional[str] = None
    media_stream_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    is_preview: bool = True


class EntitlementCheckResponse(BaseModel):
    has_access: bool
    is_entitled: bool
    reason: str
    enrolment_id: Optional[UUID] = None
    enrolment_status: Optional[str] = None


class EnrolmentActionResponse(BaseModel):
    enrolment_id: UUID
    user_id: UUID
    programme_id: UUID
    programme_slug: str
    enrolment_type: str
    status: str
    enrolled_at: datetime
    completed_at: Optional[datetime] = None
    progress_percentage: Decimal = Decimal("0.00")
    message: str


class CheckoutInitRequest(BaseModel):
    idempotency_key: Optional[str] = Field(None, max_length=255)
    return_url: Optional[str] = Field(None, max_length=1024)


class CheckoutInitResponse(BaseModel):
    status: str
    programme_id: UUID
    programme_slug: str
    financial_obligation_id: Optional[UUID] = None
    enrolment_id: Optional[UUID] = None
    amount: Decimal
    currency: str
    message: str


class PaymentAllocationEventPayload(BaseModel):
    """Supports both Group C canonical event and Group E CloudEvents payment.fulfilled format."""
    event_id: Optional[UUID] = None
    event_type: str = Field(default="payment.allocation.completed")
    payment_allocation_id: Optional[UUID] = None
    financial_obligation_id: Optional[UUID] = None
    payment_transaction_id: Optional[UUID] = None
    payer_user_id: UUID
    target_entity_type: str = Field(default="programme_enrolment")
    target_entity_id: UUID = Field(..., description="Programme UUID or Enrolment UUID")
    programme_id: Optional[UUID] = None
    allocated_amount: Decimal = Field(default=Decimal("0.00"))
    currency: str = Field(default="KES")
    occurred_at: Optional[datetime] = None


class PaymentRefundEventPayload(BaseModel):
    """Authoritative refund revocation event from Group E."""
    event_id: Optional[UUID] = None
    event_type: str = Field(default="payment.refund.completed")
    payment_allocation_id: Optional[UUID] = None
    financial_obligation_id: Optional[UUID] = None
    payer_user_id: Optional[UUID] = None
    programme_id: Optional[UUID] = None
    enrolment_id: Optional[UUID] = None
    reason: Optional[str] = Field(default="Payment refunded")


# =============================================================================
# C06: LEARNING PROGRESS & HEARTBEAT SCHEMAS
# =============================================================================

class LearnerEnrolmentItemDTO(BaseModel):
    enrolment_id: UUID
    programme_id: UUID
    programme_slug: str
    programme_title: str
    programme_summary: Optional[str] = None
    enrolment_type: str
    status: str
    enrolled_at: datetime
    completed_at: Optional[datetime] = None
    completed_lessons_count: int = 0
    total_lessons_count: int = 0
    progress_percentage: Decimal = Decimal("0.00")
    is_completed: bool = False
    last_accessed_at: Optional[datetime] = None


class LearnerLessonProgressDTO(BaseModel):
    lesson_id: UUID
    slug: str
    title: str
    content_type: str
    duration_seconds: Optional[int] = None
    display_order: int
    status: str = "not_started"
    progress_seconds: int = 0
    completed_at: Optional[datetime] = None
    last_accessed_at: Optional[datetime] = None


class LearnerModuleProgressDTO(BaseModel):
    module_id: UUID
    title: str
    description: Optional[str] = None
    display_order: int
    completed_lessons_count: int = 0
    total_lessons_count: int = 0
    is_completed: bool = False
    completed_at: Optional[datetime] = None
    lessons: List[LearnerLessonProgressDTO] = Field(default_factory=list)


class LearnerSyllabusResponse(BaseModel):
    enrolment_id: UUID
    enrolment_status: str
    programme_id: UUID
    programme_slug: str
    programme_title: str
    programme_description: Optional[str] = None
    completed_lessons_count: int
    total_lessons_count: int
    progress_percentage: Decimal
    is_completed: bool
    last_accessed_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    modules: List[LearnerModuleProgressDTO] = Field(default_factory=list)
    programme_resources: List[ResourceAttachmentResponse] = Field(default_factory=list)


class LearnerLessonDetailDTO(BaseModel):
    lesson_id: UUID
    module_id: UUID
    programme_id: UUID
    programme_slug: str
    slug: str
    title: str
    content_type: str
    body_content: Optional[str] = None
    media_storage_ref: Optional[str] = None
    media_stream_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    display_order: int
    status: str
    progress_seconds: int
    completed_at: Optional[datetime] = None
    last_accessed_at: Optional[datetime] = None
    resources: List[ResourceAttachmentResponse] = Field(default_factory=list)


class LessonHeartbeatRequest(BaseModel):
    progress_seconds: int = Field(..., ge=0, le=86400, description="Playback position in seconds")


class LessonHeartbeatResponse(BaseModel):
    enrolment_id: UUID
    lesson_id: UUID
    lesson_slug: str
    status: str
    progress_seconds: int
    is_completed: bool = False
    last_accessed_at: datetime


class LessonCompleteRequest(BaseModel):
    progress_seconds: Optional[int] = Field(default=None, ge=0, le=86400)


class LessonCompleteResponse(BaseModel):
    enrolment_id: UUID
    lesson_id: UUID
    lesson_slug: str
    lesson_status: str
    completed_at: datetime
    module_id: UUID
    module_completed_lessons_count: int
    module_total_lessons_count: int
    module_is_completed: bool
    programme_completed_lessons_count: int
    programme_total_lessons_count: int
    programme_progress_percentage: Decimal
    programme_is_completed: bool
    enrolment_status: str


class ResourceDownloadUrlResponse(BaseModel):
    resource_id: UUID
    title: str
    download_url: str
    expires_at: datetime
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None


class LearnerDashboardResponse(BaseModel):
    total_enrolments: int
    active_enrolments_count: int
    completed_enrolments_count: int
    enrolments: List[LearnerEnrolmentItemDTO] = Field(default_factory=list)


class ProgressReconcileResponse(BaseModel):
    programme_id: UUID
    total_published_lessons: int
    reconciled_enrolments_count: int
