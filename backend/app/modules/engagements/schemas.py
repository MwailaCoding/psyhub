"""Pydantic v2 Schemas for Engagements, Intake & Consent Module."""
from __future__ import annotations

import re
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# =============================================================================
# ENUMS
# =============================================================================

class RelationshipStatusEnum(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"
    REOPENED = "reopened"


class QuestionTypeEnum(str, Enum):
    TEXT = "text"
    TEXTAREA = "textarea"
    BOOLEAN = "boolean"
    SINGLE_CHOICE = "single_choice"
    MULTI_CHOICE = "multi_choice"
    LIKERT_SCALE = "likert_scale"
    NUMBER = "number"
    DATE = "date"


class SubmissionStatusEnum(str, Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    REVIEWED = "reviewed"


class ConsentRecordStatusEnum(str, Enum):
    GRANTED = "granted"
    WITHDRAWN = "withdrawn"


class AttendanceStatusEnum(str, Enum):
    ATTENDED = "attended"
    CLIENT_NO_SHOW = "client_no_show"
    PROFESSIONAL_NO_SHOW = "professional_no_show"
    LATE_ARRIVAL = "late_arrival"


class ObjectiveStatusEnum(str, Enum):
    IN_PROGRESS = "in_progress"
    ACHIEVED = "achieved"
    DISCONTINUED = "discontinued"


class ActivityStatusEnum(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    OVERDUE = "overdue"


# =============================================================================
# RELATIONSHIP SCHEMAS
# =============================================================================

class RelationshipCreateDTO(BaseModel):
    """Payload to initiate a relationship request."""
    model_config = ConfigDict(from_attributes=True)

    professional_profile_id: UUID
    client_intake_notes: Optional[str] = Field(None, max_length=1000)
    preferred_modality: Optional[str] = Field(None, max_length=64)


class RelationshipStatusUpdateDTO(BaseModel):
    """Generic payload for updating relationship status or metadata."""
    model_config = ConfigDict(from_attributes=True)

    status: Optional[RelationshipStatusEnum] = None
    reason: Optional[str] = Field(None, max_length=500)
    notes: Optional[str] = Field(None, max_length=2000)


class RelationshipPauseRequest(BaseModel):
    """Request payload to pause an active relationship."""
    model_config = ConfigDict(from_attributes=True)

    pause_reason: str = Field(..., min_length=5, max_length=500)


class RelationshipCloseRequest(BaseModel):
    """Request payload to formally terminate/close a relationship."""
    model_config = ConfigDict(from_attributes=True)

    closure_reason: Optional[str] = Field(None, min_length=5, max_length=500)
    discharge_reason: Optional[str] = Field(None, min_length=5, max_length=500)
    discharge_summary_reference: Optional[str] = None


class RelationshipReopenRequest(BaseModel):
    """Request payload to reopen a closed relationship."""
    model_config = ConfigDict(from_attributes=True)

    reopen_reason: str = Field(..., min_length=5, max_length=500)


class RelationshipSummaryDTO(BaseModel):
    """Summary representation of a relationship for paginated listing."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_user_id: UUID
    client_name: Optional[str] = None
    professional_profile_id: UUID
    professional_name: Optional[str] = None
    status: str
    initiated_by: Optional[str] = "client"
    established_at: Optional[datetime] = None
    terminated_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class RelationshipDetailDTO(BaseModel):
    """Comprehensive detail representation of a relationship."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_user_id: UUID
    professional_profile_id: UUID
    status: str
    initiated_by: Optional[str] = "client"
    established_at: Optional[datetime] = None
    terminated_at: Optional[datetime] = None
    notes: Optional[str] = None
    intake_submission_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime


# =============================================================================
# DYNAMIC INTAKE QUESTIONNAIRE SCHEMAS
# =============================================================================

class IntakeQuestionDTO(BaseModel):
    """Constituent question within an intake form template."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    intake_form_id: UUID
    question_key: str = Field(..., max_length=64)
    question_text: str
    question_type: str = "text"
    options: Optional[str] = "[]"
    is_required: bool = True
    display_order: int = 1


class IntakeFormSummaryDTO(BaseModel):
    """Summary representation of an intake questionnaire template."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    professional_profile_id: Optional[UUID] = None
    title: str
    description: Optional[str] = None
    version: int = 1
    is_active: bool = True
    question_count: Optional[int] = 0
    created_at: datetime


class IntakeFormDetailDTO(BaseModel):
    """Full questionnaire template with ordered questions."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    professional_profile_id: Optional[UUID] = None
    title: str
    description: Optional[str] = None
    version: int = 1
    is_active: bool = True
    questions: List[IntakeQuestionDTO] = Field(default_factory=list)
    created_at: datetime


class IntakeSubmissionCreateDTO(BaseModel):
    """Payload to initialize a new intake submission draft."""
    model_config = ConfigDict(from_attributes=True)

    intake_form_id: UUID
    relationship_id: Optional[UUID] = None


class IntakeAnswerDTO(BaseModel):
    """A single question-response pair within a submission."""
    model_config = ConfigDict(from_attributes=True)

    question_id: UUID
    response_value: str
    question_key: Optional[str] = None


class IntakeAnswersUpdateDTO(BaseModel):
    """Batch payload for autosaving questionnaire draft answers."""
    model_config = ConfigDict(from_attributes=True)

    answers: List[IntakeAnswerDTO] = Field(default_factory=list)


class AutosaveResultDTO(BaseModel):
    """Confirmation payload returned on successful answer autosave."""
    model_config = ConfigDict(from_attributes=True)

    submission_id: UUID
    saved_count: int
    last_saved_at: datetime


class IntakeSubmissionDTO(BaseModel):
    """Submission header representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    intake_form_id: UUID
    client_user_id: UUID
    relationship_id: Optional[UUID] = None
    submission_status: str
    submitted_at: datetime
    reviewed_at: Optional[datetime] = None
    reviewed_by_user_id: Optional[UUID] = None


class IntakeSubmissionDetailDTO(BaseModel):
    """Full submission with individual item responses."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    intake_form_id: UUID
    client_user_id: UUID
    relationship_id: Optional[UUID] = None
    submission_status: str
    submitted_at: datetime
    reviewed_at: Optional[datetime] = None
    reviewed_by_user_id: Optional[UUID] = None
    responses: List[IntakeAnswerDTO] = Field(default_factory=list)


class IntakeReviewRequest(BaseModel):
    """Professional review notes payload."""
    model_config = ConfigDict(from_attributes=True)

    clinical_review_notes: Optional[str] = Field(None, max_length=2000)


# =============================================================================
# INFORMED CONSENT SCHEMAS
# =============================================================================

class ConsentTypeDTO(BaseModel):
    """Consent type definition."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    description: str
    is_mandatory: bool = True


class ConsentVersionDTO(BaseModel):
    """Published version of a consent type with full legal text."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    consent_type_id: UUID
    version_number: str
    title: str
    content_text: str
    effective_from: datetime
    effective_to: Optional[datetime] = None
    is_published: bool = True


class ConsentTypeWithVersionDTO(BaseModel):
    """Consent type bundled with its current published version."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    consent_type_code: str
    name: str
    description: str
    is_mandatory: bool = True
    current_version: Optional[ConsentVersionDTO] = None


class ConsentRecordCreateDTO(BaseModel):
    """Payload to affirmatively grant consent to a version."""
    model_config = ConfigDict(from_attributes=True)

    consent_version_id: UUID


class ConsentRecordDTO(BaseModel):
    """Non-repudiable consent audit record."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    consent_version_id: UUID
    status: str
    granted_at: datetime
    withdrawn_at: Optional[datetime] = None
    ip_address: str
    user_agent: Optional[str] = None


class ConsentVerificationDTO(BaseModel):
    """Result of consent precondition evaluation."""
    model_config = ConfigDict(from_attributes=True)

    all_satisfied: bool
    pending_consents: List[str] = Field(default_factory=list)


class ConsentWithdrawalRequest(BaseModel):
    """Payload for withdrawing an optional consent grant."""
    model_config = ConfigDict(from_attributes=True)

    withdrawal_reason: Optional[str] = Field(None, max_length=500)


# =============================================================================
# COLLABORATIVE OBJECTIVES SCHEMAS
# =============================================================================

class ObjectiveMilestoneDTO(BaseModel):
    """Single milestone item within an objective."""
    model_config = ConfigDict(from_attributes=True)

    name: str
    completed: bool = False


class ObjectiveCreateDTO(BaseModel):
    """Payload to author a collaborative care objective."""
    model_config = ConfigDict(from_attributes=True)

    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    target_date: Optional[str] = None
    milestones: List[Dict[str, Any]] = Field(default_factory=list)


class ObjectiveUpdateDTO(BaseModel):
    """Payload to update an objective status or milestones."""
    model_config = ConfigDict(from_attributes=True)

    title: Optional[str] = Field(None, min_length=3, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    target_date: Optional[str] = None
    status: Optional[str] = None
    milestones: Optional[List[Dict[str, Any]]] = None
    completed_milestones: Optional[List[int]] = None


class ObjectiveDTO(BaseModel):
    """Co-viewable collaborative treatment objective."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    relationship_id: UUID
    title: str
    description: Optional[str] = None
    target_date: Optional[str] = None
    status: str = "in_progress"
    milestones: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime


# =============================================================================
# ADMINISTRATIVE SESSION SUMMARIES (STRICTLY NON-EHR)
# =============================================================================

PROHIBITED_CLINICAL_PATTERNS = [
    r"\b[Ff]\d{2}(?:\.\d+)?\b",       # ICD-10 psychiatric diagnostic codes (e.g. F32.9, F41.1)
    r"\bDSM(?:-[IV5]+)?\b",            # DSM reference
    r"\bICD(?:-[10|11]+)?\b",          # ICD reference
    r"\bschizophreni\w*\b",            # Diagnostic condition
    r"\bbipolar\s+(?:disorder|type)\b",# Diagnostic condition
    r"\bmajor\s+depressiv\w*\b",       # Diagnostic condition
    r"\bpsychotherapy\s+process\s+notes?\b", # EHR process note marker
    r"\bclinical\s+diagnosis\b",       # Formal clinical diagnosis
    r"\bprescription\b",               # Medication prescription
    r"\bdosage\b",                     # Medication dosage
]

_CLINICAL_REGEX = re.compile("|".join(PROHIBITED_CLINICAL_PATTERNS), re.IGNORECASE)


def assert_no_clinical_ehr_terms(value: Optional[str], field_name: str) -> None:
    """Validates that text contains strictly administrative content and NO EHR process notes or diagnostic codes."""
    if not value:
        return
    match = _CLINICAL_REGEX.search(value)
    if match:
        raise ValueError(
            f"Field '{field_name}' contains prohibited clinical EHR terminology or diagnostic code: '{match.group(0)}'. "
            "PsychHub administrative summaries strictly forbid psychotherapy process notes and diagnostic codes."
        )


class AdminSummaryCreateDTO(BaseModel):
    """Payload to author an administrative session summary.

    Strictly non-EHR: captures attendance and high-level operational action items only.
    """
    model_config = ConfigDict(from_attributes=True)

    session_id: UUID
    attendance_status: str = "attended"
    administrative_notes: Optional[str] = None
    administrative_summary: Optional[str] = None
    action_items: List[str] = Field(default_factory=list)
    client_action_items: Optional[List[str]] = None
    recommended_next_interval_days: Optional[int] = Field(None, ge=1, le=180)

    @field_validator("administrative_notes", "administrative_summary")
    @classmethod
    def validate_non_ehr_notes(cls, v: Optional[str]) -> Optional[str]:
        if v:
            assert_no_clinical_ehr_terms(v, "administrative_notes")
        return v

    @field_validator("action_items")
    @classmethod
    def validate_non_ehr_action_items(cls, items: List[str]) -> List[str]:
        for idx, item in enumerate(items):
            assert_no_clinical_ehr_terms(item, f"action_items[{idx}]")
        return items


class AdminSummaryDTO(BaseModel):
    """Co-viewable administrative session summary."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    relationship_id: UUID
    session_id: UUID
    attendance_status: str
    administrative_notes: str
    action_items: List[str] = Field(default_factory=list)
    recommended_next_interval_days: Optional[int] = None
    created_at: datetime


# =============================================================================
# FOLLOW-UP ACTIVITIES (HOMEWORK)
# =============================================================================

class FollowUpActivityCreateDTO(BaseModel):
    """Payload to assign a homework exercise."""
    model_config = ConfigDict(from_attributes=True)

    title: str = Field(..., min_length=3, max_length=255)
    instructions: str = Field(..., min_length=5, max_length=2000)
    due_date: Optional[str] = None


class FollowUpActivityUpdateDTO(BaseModel):
    """Payload for client to complete activity and provide reflections."""
    model_config = ConfigDict(from_attributes=True)

    status: Optional[str] = "completed"
    client_reflections: Optional[str] = Field(None, max_length=2000)


class FollowUpActivityDTO(BaseModel):
    """Assigned follow-up homework activity."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    relationship_id: UUID
    title: str
    instructions: str
    due_date: Optional[str] = None
    status: str = "pending"
    client_reflections: Optional[str] = None
    created_at: datetime


# =============================================================================
# SHARED RESOURCES
# =============================================================================

class ResourceAllocationCreateDTO(BaseModel):
    """Payload to share a psychoeducational resource."""
    model_config = ConfigDict(from_attributes=True)

    resource_id: UUID
    therapist_note: Optional[str] = Field(None, max_length=1000)


class ResourceAllocationDTO(BaseModel):
    """Shared resource allocation record."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    relationship_id: UUID
    resource_id: UUID
    shared_by_user_id: UUID
    therapist_note: Optional[str] = None
    shared_at: datetime


__all__ = [
    # Enums
    "RelationshipStatusEnum",
    "QuestionTypeEnum",
    "SubmissionStatusEnum",
    "ConsentRecordStatusEnum",
    "AttendanceStatusEnum",
    "ObjectiveStatusEnum",
    "ActivityStatusEnum",
    # Relationships
    "RelationshipSummaryDTO",
    "RelationshipDetailDTO",
    "RelationshipCreateDTO",
    "RelationshipStatusUpdateDTO",
    "RelationshipPauseRequest",
    "RelationshipCloseRequest",
    "RelationshipReopenRequest",
    # Dynamic Intake
    "IntakeFormSummaryDTO",
    "IntakeFormDetailDTO",
    "IntakeQuestionDTO",
    "IntakeSubmissionCreateDTO",
    "IntakeAnswerDTO",
    "IntakeAnswersUpdateDTO",
    "AutosaveResultDTO",
    "IntakeSubmissionDTO",
    "IntakeSubmissionDetailDTO",
    "IntakeReviewRequest",
    # Consent
    "ConsentTypeDTO",
    "ConsentVersionDTO",
    "ConsentTypeWithVersionDTO",
    "ConsentRecordCreateDTO",
    "ConsentRecordDTO",
    "ConsentVerificationDTO",
    "ConsentWithdrawalRequest",
    # Objectives
    "ObjectiveMilestoneDTO",
    "ObjectiveCreateDTO",
    "ObjectiveUpdateDTO",
    "ObjectiveDTO",
    # Admin Summaries
    "AdminSummaryCreateDTO",
    "AdminSummaryDTO",
    "assert_no_clinical_ehr_terms",
    # Activities
    "FollowUpActivityCreateDTO",
    "FollowUpActivityUpdateDTO",
    "FollowUpActivityDTO",
    # Resources
    "ResourceAllocationCreateDTO",
    "ResourceAllocationDTO",
]
