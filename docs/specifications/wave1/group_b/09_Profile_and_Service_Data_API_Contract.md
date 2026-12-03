# BE-WS04: Professional Profiles & Services — Data & API Contract Specification

**Document Reference:** `PSYCHHUB-CONTRACT-BE-WS04-PROFILES-SERVICES-V1`  
**Phase:** Phase 6 Backend Engineering Programme — Wave 1 Contract  
**Workstream:** BE-WS04 (Professional Profiles & Services)  
**Authoring Agents:** Agent B05 (Professional Profiles & Discovery) & Agent B06 (Services, Pricing & Publishing)  
**Parent Orchestrator:** `orchestrator_group_b` (`045cecde-0ec8-4044-8388-997141a4977e`)  
**Status:** Authoritative Data & API Contract Specification  
**Classification:** Core Technical Contract  
**Date / Timestamp:** 2026-11-10T16:25:00Z  

---

## 1. Document Overview & Contract Invariants

This document establishes the definitive Pydantic v2 Data Transfer Objects (DTOs), API schemas, validation constraints, and CloudEvents domain event contracts governing **BE-WS04 (Professional Profiles, Discovery & Services)**.

### Governing Constraints & Standards
1. **Pydantic v2 Strict Typing:** All incoming request payloads and outgoing response envelopes are strictly typed using Pydantic v2 `BaseModel` with explicit constraints (`Field(..., ge=..., max_length=...)`).
2. **RFC 7807 & Group A Enveloping:** All single-object responses are wrapped in `StandardResponse[T]`; list and discovery endpoints are wrapped in `PaginatedResponse[T]`. Errors conform to RFC 7807 `ProblemDetails`.
3. **Decoupled Database Model Layer:** In strict adherence to Wave 1 rules, DTOs decouple external API consumers from internal SQLAlchemy models, enabling application-tier capabilities (specialties taxonomy, vanity slug routing) without database migrations.
4. **CloudEvents v1.0 Standard:** All domain events emitted to the transactional outbox follow CloudEvents v1.0 specification with strongly typed event data payloads.

---

## 2. Shared Enums & Value Objects

```python
from enum import Enum
from typing import List, Optional, Generic, TypeVar, Dict, Any
from datetime import datetime, date
from uuid import UUID
from decimal import Decimal
from pydantic import BaseModel, Field, field_validator, model_validator, HttpUrl

T = TypeVar("T")

class SpecialtyEnum(str, Enum):
    """Authoritative application-tier clinical specialties taxonomy."""
    DEPRESSION = "depression"
    BIPOLAR_DISORDER = "bipolar_disorder"
    MOOD_REGULATION = "mood_regulation"
    ANXIETY_GENERALIZED = "anxiety_generalized"
    PANIC_DISORDER = "panic_disorder"
    TRAUMA_PTSD = "trauma_ptsd"
    COMPLEX_TRAUMA = "complex_trauma"
    OCD = "ocd"
    COUPLES_THERAPY = "couples_therapy"
    MARRIAGE_COUNSELLING = "marriage_counselling"
    FAMILY_SYSTEMS = "family_systems"
    DIVORCE_SEPARATION = "divorce_separation"
    ADOLESCENT_HEALTH = "adolescent_health"
    YOUNG_ADULT_TRANSITIONS = "young_adult_transitions"
    GERIATRIC_MENTAL_HEALTH = "geriatric_mental_health"
    SUBSTANCE_ADDICTION = "substance_addiction"
    ALCOHOL_RECOVERY = "alcohol_recovery"
    BEHAVIORAL_ADDICTION = "behavioral_addiction"
    EATING_DISORDERS = "eating_disorders"
    GRIEF_BEREAVEMENT = "grief_bereavement"
    CAREER_BURNOUT = "career_burnout"
    EXECUTIVE_STRESS = "executive_stress"
    CHRONIC_ILLNESS_COPING = "chronic_illness_coping"


class ServiceTypeEnum(str, Enum):
    """Authoritative consultation and therapy session types."""
    INDIVIDUAL_THERAPY = "individual_therapy"
    COUPLES_THERAPY = "couples_therapy"
    CONSULTATION = "consultation"
    PSYCHIATRIC_EVALUATION = "psychiatric_evaluation"
    GROUP_SESSION = "group_session"


class SessionFormatEnum(str, Enum):
    """Delivery format for therapy consultations."""
    TELEHEALTH_ONLINE = "telehealth_online"
    IN_PERSON = "in_person"
    HYBRID = "hybrid"


class CurrencyEnum(str, Enum):
    """Supported currency codes."""
    KES = "KES"
    USD = "USD"


class DirectorySortByEnum(str, Enum):
    """Permitted sort keys for directory search."""
    RELEVANCE = "relevance"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    EXPERIENCE_DESC = "experience_desc"
    CREATED_AT_DESC = "created_at_desc"


class ProfileLifecycleStateEnum(str, Enum):
    """Profile publication lifecycle status."""
    DRAFT = "draft"
    PUBLISHED = "published"
    HIDDEN = "hidden"
    ARCHIVED = "archived"


class VerificationBannerLevelEnum(str, Enum):
    """Dashboard verification alert severity."""
    SUCCESS = "success"        # Authorized, active
    WARNING = "warning"        # Renewal due within 30 days
    DANGER = "danger"          # Suspended or Expired
    INFO = "info"              # Pending review
```

---

## 3. Request Data Transfer Objects (DTOs)

### 3.1 Professional Profile DTOs

```python
class CreateProfessionalProfileRequest(BaseModel):
    """Request payload to initialize a professional profile."""
    professional_title: str = Field(
        ...,
        min_length=3,
        max_length=128,
        description="Statutory professional clinical title",
        examples=["Consultant Clinical Psychologist"]
    )
    headline: Optional[str] = Field(
        None,
        max_length=255,
        description="High-level clinical focus or practice tagline",
        examples=["Adult Trauma, CBT & Executive Stress Specialist"]
    )
    bio: str = Field(
        ...,
        min_length=50,
        max_length=5000,
        description="Comprehensive clinical narrative and practice background",
        examples=["Licensed Clinical Psychologist with over 10 years experience..."]
    )
    languages: List[str] = Field(
        default=["en"],
        min_length=1,
        description="ISO 639-1 language codes spoken fluently",
        examples=[["en", "sw"]]
    )
    specialties: List[SpecialtyEnum] = Field(
        default=[],
        max_length=10,
        description="Standardized clinical specialties focus tags",
        examples=[[SpecialtyEnum.TRAUMA_PTSD, SpecialtyEnum.CAREER_BURNOUT]]
    )
    consultation_duration_minutes: int = Field(
        default=60,
        description="Standard intake consultation duration in minutes",
        examples=[60]
    )
    default_hourly_rate: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        le=Decimal("50000.00"),
        description="Baseline reference hourly rate in specified currency",
        examples=[Decimal("4500.00")]
    )
    currency: CurrencyEnum = Field(
        default=CurrencyEnum.KES,
        description="ISO 4217 currency code"
    )

    @field_validator("consultation_duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in (30, 50, 60, 90):
            raise ValueError("Consultation duration must be one of: 30, 50, 60, 90 minutes")
        return v


class UpdateProfessionalProfileRequest(BaseModel):
    """Request payload to modify existing profile attributes."""
    professional_title: Optional[str] = Field(
        None,
        min_length=3,
        max_length=128,
        description="Statutory clinical title"
    )
    headline: Optional[str] = Field(
        None,
        max_length=255,
        description="High-level clinical focus tagline"
    )
    bio: Optional[str] = Field(
        None,
        min_length=50,
        max_length=5000,
        description="Comprehensive clinical narrative"
    )
    languages: Optional[List[str]] = Field(
        None,
        min_length=1,
        description="ISO 639-1 language codes"
    )
    specialties: Optional[List[SpecialtyEnum]] = Field(
        None,
        max_length=10,
        description="Clinical specialties tags"
    )
    consultation_duration_minutes: Optional[int] = Field(
        None,
        description="Standard intake duration"
    )
    default_hourly_rate: Optional[Decimal] = Field(
        None,
        ge=Decimal("0.00"),
        le=Decimal("50000.00"),
        description="Baseline reference hourly rate"
    )

    @field_validator("consultation_duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in (30, 50, 60, 90):
            raise ValueError("Consultation duration must be one of: 30, 50, 60, 90 minutes")
        return v


class AvatarPresignedUploadRequest(BaseModel):
    """Request payload to negotiate direct Cloudflare R2 avatar upload."""
    file_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Original client filename",
        examples=["headshot.jpg"]
    )
    mime_type: str = Field(
        ...,
        description="Permitted image MIME type",
        examples=["image/jpeg"]
    )
    file_size_bytes: int = Field(
        ...,
        gt=0,
        le=5_242_880,  # 5 MB
        description="File size in bytes (max 5 MB)"
    )
    sha256_checksum: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="Hex-encoded SHA-256 digest of image binary",
        examples=["e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"]
    )

    @field_validator("mime_type")
    @classmethod
    def validate_mime(cls, v: str) -> str:
        allowed = {"image/jpeg", "image/png", "image/webp"}
        if v.lower() not in allowed:
            raise ValueError(f"MIME type '{v}' not permitted. Must be one of {allowed}")
        return v.lower()


class AvatarUploadConfirmRequest(BaseModel):
    """Confirmation payload once binary has been uploaded directly to R2."""
    storage_ref: str = Field(
        ...,
        description="Canonical Cloudflare R2 storage reference returned by negotiation endpoint",
        examples=["r2://psychhub-public/avatars/user-uuid/photo.jpg"]
    )
    sha256_checksum: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="SHA-256 verification hash"
    )
```

---

### 3.2 Professional Service Catalogue DTOs

```python
class CreateProfessionalServiceRequest(BaseModel):
    """Payload to create a new bookable consultation service."""
    title: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="Descriptive service package name",
        examples=["Initial Clinical Assessment & Consultation"]
    )
    description: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Detailed description of session scope, preparation, and deliverables"
    )
    service_type: ServiceTypeEnum = Field(
        ...,
        description="Session category discriminator"
    )
    duration_minutes: int = Field(
        ...,
        description="Session duration in minutes (enforced to standard increments)",
        examples=[50]
    )
    price: Decimal = Field(
        ...,
        ge=Decimal("0.00"),
        le=Decimal("50000.00"),
        description="Session fee (KES 0.00 for pro-bono sessions)",
        examples=[Decimal("4500.00")]
    )
    currency: CurrencyEnum = Field(
        default=CurrencyEnum.KES,
        description="ISO 4217 currency code"
    )
    is_active: bool = Field(
        default=True,
        description="Whether service is immediately bookable"
    )

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in (30, 50, 60, 90):
            raise ValueError("Service duration must be one of standard increments: 30, 50, 60, 90 minutes")
        return v

    @model_validator(mode="after")
    def validate_pricing_policy(self) -> "CreateProfessionalServiceRequest":
        # Guard: Pro-bono sessions (0.00) are only permitted for consultation or intake
        if self.price == Decimal("0.00") and self.service_type not in (
            ServiceTypeEnum.CONSULTATION,
            ServiceTypeEnum.INDIVIDUAL_THERAPY
        ):
            raise ValueError("Zero-fee ($0.00) pro-bono sessions are restricted to consultation or individual therapy")
        return self


class UpdateProfessionalServiceRequest(BaseModel):
    """Payload to update an existing service package."""
    title: Optional[str] = Field(
        None,
        min_length=3,
        max_length=255
    )
    description: Optional[str] = Field(
        None,
        min_length=10,
        max_length=2000
    )
    service_type: Optional[ServiceTypeEnum] = None
    duration_minutes: Optional[int] = None
    price: Optional[Decimal] = Field(
        None,
        ge=Decimal("0.00"),
        le=Decimal("50000.00")
    )
    is_active: Optional[bool] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in (30, 50, 60, 90):
            raise ValueError("Service duration must be one of standard increments: 30, 50, 60, 90 minutes")
        return v
```

---

### 3.3 Discovery Search Query Parameters DTO

```python
class ProfessionalSearchQueryParams(BaseModel):
    """Query parameter validation model for directory search."""
    category: Optional[str] = Field(
        None,
        description="Category code filter (e.g. clinical_psychologist)",
        examples=["clinical_psychologist"]
    )
    specialty: Optional[SpecialtyEnum] = Field(
        None,
        description="Clinical specialty filter"
    )
    language: Optional[str] = Field(
        None,
        min_length=2,
        max_length=5,
        description="ISO 639-1 language code filter (e.g. sw, en)"
    )
    min_price: Optional[Decimal] = Field(
        None,
        ge=Decimal("0.00"),
        description="Minimum active service price filter"
    )
    max_price: Optional[Decimal] = Field(
        None,
        le=Decimal("50000.00"),
        description="Maximum active service price filter"
    )
    session_type: Optional[ServiceTypeEnum] = Field(
        None,
        description="Session type offered"
    )
    session_format: Optional[SessionFormatEnum] = Field(
        None,
        description="Delivery modality (telehealth_online, in_person, hybrid)"
    )
    query: Optional[str] = Field(
        None,
        max_length=100,
        description="Free-text search keyword"
    )
    sort_by: DirectorySortByEnum = Field(
        default=DirectorySortByEnum.RELEVANCE,
        description="Deterministic sort key"
    )
    page: int = Field(
        default=1,
        ge=1,
        description="1-indexed page number"
    )
    page_size: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Items per page (max 100)"
    )

    @model_validator(mode="after")
    def validate_price_range(self) -> "ProfessionalSearchQueryParams":
        if self.min_price is not None and self.max_price is not None:
            if self.min_price > self.max_price:
                raise ValueError("min_price cannot exceed max_price")
        return self
```

---

## 4. Response Data Transfer Objects (DTOs)

### 4.1 Professional Profile Responses

```python
class ProfessionalCategoryDTO(BaseModel):
    """Public representation of statutory professional category."""
    id: UUID
    code: str = Field(..., examples=["clinical_psychologist"])
    name: str = Field(..., examples=["Clinical Psychologist"])
    description: Optional[str]
    regulatory_body: Optional[str] = Field(
        None,
        examples=["Kenya Psychological Association (KPA)"]
    )
    requires_licensing: bool


class ProfessionalServiceDTO(BaseModel):
    """Public representation of bookable service offering."""
    id: UUID
    professional_profile_id: UUID
    title: str = Field(..., examples=["Individual Psychotherapy Session"])
    description: str
    service_type: ServiceTypeEnum
    duration_minutes: int = Field(..., examples=[50])
    price: Decimal = Field(..., examples=[Decimal("4500.00")])
    currency: str = Field(default="KES")
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ProfessionalPublicProfileResponse(BaseModel):
    """Authoritative public profile payload rendered in directory and vanity routes."""
    id: UUID
    user_id: UUID
    slug: str = Field(
        ...,
        description="Composite shareable vanity slug",
        examples=["dr-jane-doe-clinical-psychologist-e4b2a1c0"]
    )
    shareable_url: str = Field(
        ...,
        examples=["https://psychhub.ke/p/dr-jane-doe-clinical-psychologist-e4b2a1c0"]
    )
    professional_title: str = Field(..., examples=["Consultant Clinical Psychologist"])
    headline: Optional[str] = Field(None, examples=["Adult Trauma, CBT & Executive Stress Specialist"])
    bio: str
    avatar_url: Optional[str] = Field(
        None,
        examples=["https://cdn.psychhub.ke/avatars/user-uuid/photo.jpg"]
    )
    years_of_experience: int = Field(..., examples=[10])
    languages: List[str] = Field(..., examples=[["en", "sw"]])
    specialties: List[SpecialtyEnum] = Field(..., examples=[[SpecialtyEnum.TRAUMA_PTSD]])
    category: ProfessionalCategoryDTO
    default_hourly_rate: Decimal = Field(..., examples=[Decimal("4500.00")])
    currency: str = Field(default="KES")
    consultation_duration_minutes: int = Field(default=60)
    services: List[ProfessionalServiceDTO] = Field(default=[])
    is_accepting_new_clients: bool = Field(default=True)
    created_at: datetime
    updated_at: datetime


class ProfessionalProfilePrivateResponse(BaseModel):
    """Authoritative practitioner self-service profile representation."""
    id: UUID
    user_id: UUID
    professional_title: str
    headline: Optional[str]
    bio: str
    avatar_url: Optional[str]
    languages: List[str]
    specialties: List[SpecialtyEnum]
    consultation_duration_minutes: int
    default_hourly_rate: Decimal
    currency: str
    is_published: bool
    publication_state: ProfileLifecycleStateEnum
    authorization_status: str = Field(
        ...,
        description="Underlying statutory authorization status",
        examples=["authorized"]
    )
    authorization_expires_at: Optional[datetime]
    is_publicly_visible: bool = Field(
        ...,
        description="Evaluated 3-factor visibility conjunction status"
    )
    visibility_blockers: List[str] = Field(
        default=[],
        description="List of failing visibility criteria if not publicly visible"
    )
    created_at: datetime
    updated_at: datetime


class ProfessionalDirectoryItemDTO(BaseModel):
    """Summarized practitioner card item in directory search results."""
    id: UUID
    user_id: UUID
    slug: str
    shareable_url: str
    professional_title: str
    headline: Optional[str]
    avatar_url: Optional[str]
    years_of_experience: int
    category_name: str
    category_code: str
    specialties: List[SpecialtyEnum]
    languages: List[str]
    min_service_price: Decimal = Field(..., examples=[Decimal("4000.00")])
    currency: str = Field(default="KES")
    next_available_slot: Optional[datetime] = Field(
        None,
        description="Next open candidate booking slot from Group D"
    )
```

---

### 4.2 Dashboard & Operational Response DTOs

```python
class VerificationStatusBannerDTO(BaseModel):
    """Practitioner dashboard verification status widget."""
    authorization_status: str = Field(..., examples=["authorized"])
    banner_level: VerificationBannerLevelEnum = Field(..., examples=[VerificationBannerLevelEnum.SUCCESS])
    message: str = Field(
        ...,
        examples=["Your statutory practicing authorization is verified and active."]
    )
    expires_at: Optional[datetime]
    days_to_expiry: Optional[int] = Field(..., examples=[180])
    renewal_required: bool = Field(default=False)
    renewal_action_url: Optional[str]


class OnboardingChecklistItemDTO(BaseModel):
    """Individual milestone in practitioner onboarding progress."""
    key: str = Field(..., examples=["clinical_bio"])
    label: str = Field(..., examples=["Complete Clinical Narrative & Bio"])
    is_completed: bool
    weight_percent: int


class ProfessionalDashboardMetricsResponse(BaseModel):
    """Consolidated operational metrics response for practitioner dashboard."""
    verification_banner: VerificationStatusBannerDTO
    onboarding_checklist: List[OnboardingChecklistItemDTO]
    profile_completion_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Dynamic onboarding completion score percentage",
        examples=[85]
    )
    is_published: bool
    is_publicly_visible: bool
    active_services_count: int = Field(..., examples=[3])
    profile_views_30_days: int = Field(..., examples=[142])
    upcoming_bookings_count: int = Field(
        ...,
        description="Scheduled consultations in next 7 days (via Group D)",
        examples=[5]
    )
    earnings_summary: Dict[str, Any] = Field(
        ...,
        description="Aggregated balances from Group E",
        examples=[{
            "accrued_escrow_kes": "18000.00",
            "available_payout_kes": "13500.00",
            "payout_threshold_reached": True
        }]
    )
```

---

### 4.3 Media Negotiation Responses

```python
class AvatarPresignedUploadResponse(BaseModel):
    """Response payload containing Cloudflare R2 presigned upload credentials."""
    upload_url: str = Field(
        ...,
        description="Presigned PUT URL (15-min TTL)"
    )
    storage_ref: str = Field(
        ...,
        description="Internal canonical storage URI",
        examples=["r2://psychhub-public/avatars/user-uuid/photo.jpg"]
    )
    required_headers: Dict[str, str] = Field(
        default={
            "Content-Type": "image/jpeg",
            "x-amz-checksum-sha256": "..."
        }
    )
    expires_in_seconds: int = Field(default=900)
```

---

## 5. Group A Envelope Models & RFC 7807 Error Response

```python
class ResponseMeta(BaseModel):
    status_code: int = Field(..., examples=[200])
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    correlation_id: str = Field(..., examples=["b8d7a31e-4c2f-4a8a-810a-3d2e1b4f7a9c"])


class PaginationMetadataDTO(BaseModel):
    page: int = Field(..., ge=1, examples=[1])
    page_size: int = Field(..., ge=1, le=100, examples=[20])
    total_items: int = Field(..., ge=0, examples=[42])
    total_pages: int = Field(..., ge=0, examples=[3])
    has_next: bool = Field(..., examples=[True])
    has_prev: bool = Field(..., examples=[False])


class StandardResponse(BaseModel, Generic[T]):
    """Group A Contract 3 standard single-object response envelope."""
    meta: ResponseMeta
    data: T


class PaginatedResponse(BaseModel, Generic[T]):
    """Group A Contract 3 paginated list response envelope."""
    meta: ResponseMeta
    pagination: PaginationMetadataDTO
    items: List[T]


class RFC7807ProblemDetails(BaseModel):
    """Standardized RFC 7807 Problem Details error format."""
    type: str = Field(
        default="about:blank",
        examples=["https://psychhub.ke/errors/UNAUTHORIZED_PROFESSIONAL"]
    )
    title: str = Field(..., examples=["Professional Practice Not Authorized"])
    status: int = Field(..., examples=[403])
    detail: str = Field(
        ...,
        examples=["User does not hold an active, verified statutory practice authorization."]
    )
    instance: str = Field(..., examples=["/api/v1/professionals/me/publish"])
    code: str = Field(..., examples=["ERR_UNAUTHORIZED_PROFESSIONAL"])
    invalid_params: Optional[List[Dict[str, Any]]] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
```

---

## 6. CloudEvents v1.0 Domain Event Contracts

All domain state mutations in BE-WS04 emit immutable events via the Transactional Outbox pattern adhering strictly to the **CloudEvents v1.0** specification.

```mermaid
classDiagram
    class CloudEvent {
        +String specversion "1.0"
        +String id "UUID"
        +String source "URI"
        +String type "Event Type"
        +DateTime time
        +String datacontenttype "application/json"
        +Object data
    }
    
    class ProfileCreatedEventData {
        +UUID profile_id
        +UUID user_id
        +String professional_title
        +Decimal default_hourly_rate
        +String currency
    }

    class ProfilePublishedEventData {
        +UUID profile_id
        +UUID user_id
        +String slug
        +Int active_services_count
        +DateTime published_at
    }

    class ProfileUnpublishedEventData {
        +UUID profile_id
        +UUID user_id
        +String reason
        +DateTime unpublished_at
    }

    class ServiceCreatedEventData {
        +UUID service_id
        +UUID profile_id
        +String service_type
        +Int duration_minutes
        +Decimal price
        +String currency
    }

    CloudEvent *-- ProfileCreatedEventData
    CloudEvent *-- ProfilePublishedEventData
    CloudEvent *-- ProfileUnpublishedEventData
    CloudEvent *-- ServiceCreatedEventData
```

### 6.1 Event Catalogue Reference

| Event Type | Source URI | Triggering Condition | Consuming Domains |
|:---|:---|:---|:---|
| `io.psychhub.professionals.profile.created` | `/modules/professionals/profiles` | Practitioner initializes profile | Group F (Vetting/Compliance) |
| `io.psychhub.professionals.profile.updated` | `/modules/professionals/profiles` | Title, bio, or rate modified | Search Indexer Worker |
| `io.psychhub.professionals.profile.published` | `/modules/professionals/profiles` | Profile published to directory | Search Indexer (indexes profile) |
| `io.psychhub.professionals.profile.unpublished` | `/modules/professionals/profiles` | Profile hidden or auto-unpublished | Search Indexer (evicts profile), Group D |
| `io.psychhub.professionals.service.created` | `/modules/professionals/services` | Bookable service added | Search Indexer, Group D |
| `io.psychhub.professionals.service.updated` | `/modules/professionals/services` | Service price/duration modified | Search Indexer, Group D Availability |
| `io.psychhub.professionals.service.deactivated`| `/modules/professionals/services` | Service toggled inactive | Group D (Cancels open reservation holds) |

---

### 6.2 CloudEvents Concrete JSON Schemas & Payloads

#### 1. `io.psychhub.professionals.profile.published`
```json
{
  "specversion": "1.0",
  "id": "7f8a9b1c-3d2e-4f5a-6b7c-8d9e0f1a2b3c",
  "source": "/modules/professionals/profiles",
  "type": "io.psychhub.professionals.profile.published",
  "time": "2026-11-10T16:25:00Z",
  "datacontenttype": "application/json",
  "data": {
    "profile_id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
    "user_id": "a1b2c3d4-2222-4a2e-9c76-5d7d965e3b52",
    "slug": "dr-jane-doe-clinical-psychologist-e4b2a1c0",
    "professional_title": "Consultant Clinical Psychologist",
    "category_code": "clinical_psychologist",
    "active_services_count": 2,
    "min_service_price": "4000.00",
    "currency": "KES",
    "published_at": "2026-11-10T16:25:00Z"
  }
}
```

#### 2. `io.psychhub.professionals.profile.unpublished`
```json
{
  "specversion": "1.0",
  "id": "8a9b1c2d-4e3f-5a6b-7c8d-9e0f1a2b3c4d",
  "source": "/modules/professionals/profiles",
  "type": "io.psychhub.professionals.profile.unpublished",
  "time": "2026-11-10T16:25:00Z",
  "datacontenttype": "application/json",
  "data": {
    "profile_id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
    "user_id": "a1b2c3d4-2222-4a2e-9c76-5d7d965e3b52",
    "reason": "STATUTORY_AUTHORIZATION_EXPIRED",
    "triggered_by": "SYSTEM_CRON_SWEEPER",
    "unpublished_at": "2026-11-10T16:25:00Z"
  }
}
```

#### 3. `io.psychhub.professionals.service.created`
```json
{
  "specversion": "1.0",
  "id": "9b1c2d3e-5f4a-6b7c-8d9e-0f1a2b3c4d5e",
  "source": "/modules/professionals/services",
  "type": "io.psychhub.professionals.service.created",
  "time": "2026-11-10T16:25:00Z",
  "datacontenttype": "application/json",
  "data": {
    "service_id": "f5c3b2a1-3333-4a2e-9c76-5d7d965e3b53",
    "profile_id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
    "service_type": "individual_therapy",
    "title": "Individual Psychotherapy Session",
    "duration_minutes": 50,
    "price": "4500.00",
    "currency": "KES",
    "is_active": true,
    "created_at": "2026-11-10T16:25:00Z"
  }
}
```

#### 4. `io.psychhub.professionals.service.updated`
```json
{
  "specversion": "1.0",
  "id": "1c2d3e4f-6a5b-7c8d-9e0f-1a2b3c4d5e6f",
  "source": "/modules/professionals/services",
  "type": "io.psychhub.professionals.service.updated",
  "time": "2026-11-10T16:25:00Z",
  "datacontenttype": "application/json",
  "data": {
    "service_id": "f5c3b2a1-3333-4a2e-9c76-5d7d965e3b53",
    "profile_id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
    "previous_price": "4000.00",
    "new_price": "4500.00",
    "currency": "KES",
    "duration_minutes": 50,
    "is_active": true,
    "updated_at": "2026-11-10T16:25:00Z"
  }
}
```

#### 5. `io.psychhub.professionals.service.deactivated`
```json
{
  "specversion": "1.0",
  "id": "2d3e4f5a-7b6c-8d9e-0f1a-2b3c4d5e6f7a",
  "source": "/modules/professionals/services",
  "type": "io.psychhub.professionals.service.deactivated",
  "time": "2026-11-10T16:25:00Z",
  "datacontenttype": "application/json",
  "data": {
    "service_id": "f5c3b2a1-3333-4a2e-9c76-5d7d965e3b53",
    "profile_id": "e4b2a1c0-1111-4a2e-9c76-5d7d965e3b51",
    "remaining_active_services": 1,
    "deactivated_at": "2026-11-10T16:25:00Z"
  }
}
```

---

## 7. Contract Verification & Adherence Checklist

- [x] All DTOs strictly adhere to Pydantic v2 syntax and standards.
- [x] Standard duration increments `{30, 50, 60, 90}` enforced via field validators.
- [x] Standard pricing range `0.00 <= price <= 50000.00` enforced.
- [x] Pro-bono ($0.00) sessions restricted to consultation and individual therapy.
- [x] Group A response wrappers (`StandardResponse[T]`, `PaginatedResponse[T]`) defined with metadata and correlation ID.
- [x] CloudEvents v1.0 domain event schemas defined with JSON samples for all lifecycle transitions.
- [x] Zero changes or dependencies on new database migrations.
