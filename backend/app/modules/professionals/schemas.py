"""Professional Management Pydantic Schemas."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_SERVICE_DURATIONS: frozenset[int] = frozenset({30, 50, 60, 90})


class ApplicationCreateRequest(BaseModel):
    category_id: UUID
    personal_statement: Optional[str] = Field(None, min_length=20)
    years_of_experience: int = Field(0, ge=0)


class ApplicationResponse(BaseModel):
    id: UUID
    user_id: UUID
    category_id: UUID
    status: str
    personal_statement: Optional[str] = None
    years_of_experience: int
    submitted_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class CredentialUploadUrlRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., pattern="^(application/pdf|image/png|image/jpeg)$")
    file_size_bytes: int = Field(..., ge=1, le=20_971_520)  # Max 20 MB
    sha256_checksum: Optional[str] = Field(None, min_length=64, max_length=64)


class PresignedUploadResponseDTO(BaseModel):
    upload_url: str
    storage_ref: str
    expires_in_seconds: int = 900
    required_headers: Dict[str, str] = Field(default_factory=dict)


class AvatarPresignedUploadRequest(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(...)
    file_size_bytes: int = Field(..., ge=1)
    sha256_checksum: Optional[str] = Field(None, min_length=64, max_length=64)


class AvatarPresignedUploadResponse(BaseModel):
    upload_url: str
    storage_ref: str
    expires_in_seconds: int = 900
    required_headers: Dict[str, str] = Field(default_factory=dict)


class CredentialCreateRequest(BaseModel):
    credential_type: str = Field(..., min_length=1, max_length=64)
    issuing_authority: str = Field(..., min_length=1, max_length=255)
    credential_number: str = Field(..., min_length=1, max_length=128)
    issue_date: date
    expiry_date: date
    storage_ref: str = Field(..., min_length=1, max_length=512)
    file_name: str = Field(..., min_length=1, max_length=255)
    file_size_bytes: int = Field(..., ge=1, le=20_971_520)
    mime_type: str = Field(..., pattern="^(application/pdf|image/png|image/jpeg)$")
    sha256_checksum: str = Field(..., min_length=64, max_length=64)


class CredentialResponse(BaseModel):
    id: UUID
    professional_profile_id: UUID
    credential_type: str
    issuing_authority: str
    credential_number: str
    issue_date: date
    expiry_date: date
    verification_status: str
    storage_ref: str
    file_name: str
    file_size_bytes: int
    mime_type: str
    uploaded_at: datetime


class DocumentViewResponse(BaseModel):
    download_url: str
    expires_in_seconds: int = 900
    file_name: str
    mime_type: str


class ApplicationReviewDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    notes: str = Field(..., min_length=5)
    decision_reason: Optional[str] = None


class AuthorizationDecisionResponse(BaseModel):
    application_id: UUID
    status: str
    authorization_id: Optional[UUID] = None
    authorization_status: Optional[str] = None
    message: str


class ProfessionalProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Optional[str] = Field(None, min_length=3, max_length=160, pattern=r"^[a-z0-9-]+$")
    professional_title: Optional[str] = Field(None, max_length=128)
    headline: Optional[str] = Field(None, max_length=255)
    bio: Optional[str] = None
    avatar_url: Optional[str] = Field(None, max_length=512)
    consultation_duration_minutes: Optional[int] = Field(None, ge=15, le=180)
    default_hourly_rate: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)


class ProfessionalProfileDTO(BaseModel):
    id: UUID
    user_id: UUID
    slug: Optional[str] = None
    professional_title: Optional[str] = None
    headline: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    consultation_duration_minutes: int
    default_hourly_rate: Decimal
    currency: str
    is_published: bool
    authorization_status: Optional[str] = None
    authorization_expires_at: Optional[datetime] = None
    active_services_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProfilePublishResponse(BaseModel):
    is_published: bool
    public_url: str
    message: str


class ProfessionalServiceCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5)
    service_type: str = Field(..., min_length=1, max_length=32)
    duration_minutes: int = Field(...)
    price: Decimal = Field(..., ge=0)
    currency: str = Field("KES", min_length=3, max_length=3)
    is_active: bool = True

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in VALID_SERVICE_DURATIONS:
            raise ValueError(f"duration_minutes must be one of {sorted(VALID_SERVICE_DURATIONS)}")
        return v


class ProfessionalServiceUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, min_length=5)
    service_type: Optional[str] = Field(None, min_length=1, max_length=32)
    duration_minutes: Optional[int] = Field(None)
    price: Optional[Decimal] = Field(None, ge=0)
    currency: Optional[str] = Field(None, min_length=3, max_length=3)
    is_active: Optional[bool] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in VALID_SERVICE_DURATIONS:
            raise ValueError(f"duration_minutes must be one of {sorted(VALID_SERVICE_DURATIONS)}")
        return v


class ProfessionalServiceDTO(BaseModel):
    id: UUID
    professional_profile_id: UUID
    title: str
    description: str
    service_type: str
    duration_minutes: int
    price: Decimal
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PublicProfessionalItemDTO(BaseModel):
    id: UUID
    slug: Optional[str] = None
    professional_title: str
    headline: Optional[str] = None
    bio: str
    avatar_url: Optional[str] = None
    consultation_duration_minutes: int
    default_hourly_rate: Decimal
    currency: str
    category_name: Optional[str] = None
    active_services_count: int


class PublicProfessionalDetailDTO(PublicProfessionalItemDTO):
    services: List[ProfessionalServiceDTO] = Field(default_factory=list)


class ProfessionalDashboardResponse(BaseModel):
    profile_completion_percentage: int
    verification_banner: Dict[str, Any]
    active_services_count: int
    total_bookings_completed: int
    estimated_net_earnings: Decimal
    currency: str
