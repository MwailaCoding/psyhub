"""Pydantic Request and Response Schemas for Administration Domain Module (M1).

Adheres strictly to RFC 7807 problem details, typed response envelopes,
and database constraint invariants for PostgreSQL 18.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
import uuid
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# =============================================================================
# Staff Management & RBAC Schemas
# =============================================================================

class StaffRoleItemDTO(BaseModel):
    """Assigned role metadata for a staff member."""
    model_config = ConfigDict(from_attributes=True)

    role_name: str = Field(..., description="Unique role identifier")
    description: Optional[str] = Field(default=None, description="Human-readable role description")
    assigned_at: Optional[datetime] = Field(default=None, description="Timestamp of role assignment")


class StaffStatusHistoryItemDTO(BaseModel):
    """Historical status mutation entry for user lifecycle auditing."""
    model_config = ConfigDict(from_attributes=True)

    old_status: str = Field(..., description="Prior account status")
    new_status: str = Field(..., description="New account status")
    reason: str = Field(..., description="Administrative justification")
    changed_at: datetime = Field(..., description="Timestamp of status mutation")
    changed_by_user_id: Optional[UUID] = Field(default=None, description="Acting staff user ID")


class StaffMemberDTO(BaseModel):
    """Summary DTO representing a staff member in staff directory listings."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Unique central user ID")
    email: str = Field(..., description="Primary email address")
    first_name: str = Field(..., description="Staff first name")
    last_name: str = Field(..., description="Staff surname")
    display_name: Optional[str] = Field(default=None, description="Public / internal display name")
    account_status: str = Field(..., description="Account status: pending_verification, active, suspended, deactivated")
    email_verified: bool = Field(default=False, description="Whether email has been verified")
    phone_number: Optional[str] = Field(default=None, description="Contact phone number")
    phone_verified: bool = Field(default=False, description="Whether phone has been verified")
    roles: List[str] = Field(default_factory=list, description="List of assigned role slugs")
    failed_login_attempts: int = Field(default=0, description="Consecutive failed authentication attempts")
    locked_until: Optional[datetime] = Field(default=None, description="Lockout expiry timestamp")
    created_at: datetime = Field(..., description="Account creation timestamp")
    updated_at: datetime = Field(..., description="Last record update timestamp")


class StaffDetailDTO(BaseModel):
    """Comprehensive staff profile with assigned roles, sessions count, and status audit trail."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Unique central user ID")
    email: str = Field(..., description="Primary email address")
    first_name: str = Field(..., description="Staff first name")
    last_name: str = Field(..., description="Staff surname")
    display_name: Optional[str] = Field(default=None, description="Internal display name")
    phone_number: Optional[str] = Field(default=None, description="Contact phone number")
    account_status: str = Field(..., description="Account status")
    email_verified: bool = Field(default=False, description="Whether email has been verified")
    phone_verified: bool = Field(default=False, description="Whether phone has been verified")
    failed_login_attempts: int = Field(default=0, description="Consecutive failed authentication attempts")
    locked_until: Optional[datetime] = Field(default=None, description="Lockout expiry timestamp")
    roles: List[StaffRoleItemDTO] = Field(default_factory=list, description="Assigned roles with metadata")
    active_sessions_count: int = Field(default=0, description="Count of currently active, unrevoked auth sessions")
    status_history: List[StaffStatusHistoryItemDTO] = Field(default_factory=list, description="Historical status transitions")
    created_at: datetime = Field(..., description="Account creation timestamp")
    updated_at: datetime = Field(..., description="Last record update timestamp")


class StaffCreateRequest(BaseModel):
    """Payload for onboarding a new staff member."""
    email: str = Field(..., min_length=5, max_length=255, description="Staff corporate email address")
    password: str = Field(..., min_length=12, max_length=128, description="Initial strong password (min 12 chars)")
    first_name: str = Field(..., min_length=1, max_length=100, description="Staff first name")
    last_name: str = Field(..., min_length=1, max_length=100, description="Staff surname")
    phone_number: Optional[str] = Field(default=None, max_length=32, description="Staff phone number")
    roles: List[str] = Field(..., min_length=1, description="List of operational roles to assign initially")
    account_status: Optional[str] = Field(default="active", pattern="^(active|pending_verification)$", description="Initial account status")


class StaffStatusUpdateRequest(BaseModel):
    """Payload for updating user account status and triggering session killswitch."""
    status: str = Field(..., pattern="^(active|suspended|deactivated)$", description="Target account status")
    reason: str = Field(..., min_length=3, max_length=500, description="Mandatory administrative justification")
    revoke_all_sessions: bool = Field(default=True, description="Whether to revoke all active sessions immediately")


class StaffStatusUpdateResponseDTO(BaseModel):
    """Result of an account status transition and session killswitch."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Target user ID")
    previous_status: str = Field(..., description="Status prior to mutation")
    current_status: str = Field(..., description="New active status")
    sessions_revoked: int = Field(..., description="Number of sessions invalidated")
    reason: str = Field(..., description="Administrative reason")
    updated_at: datetime = Field(..., description="Timestamp of update")


class StaffRoleAssignRequest(BaseModel):
    """Payload for granting an operational role to a user."""
    role_name: str = Field(..., min_length=2, max_length=64, description="Target operational role identifier")


class StaffRoleAssignmentDTO(BaseModel):
    """Confirmation payload for role assignment."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Target user ID")
    assigned_role: str = Field(..., description="Role that was assigned")
    assigned_at: datetime = Field(..., description="Timestamp of assignment")
    assigned_by_user_id: Optional[UUID] = Field(default=None, description="Acting platform administrator ID")
    all_roles: List[str] = Field(default_factory=list, description="All roles currently held by the user")


class StaffRoleRevocationDTO(BaseModel):
    """Confirmation payload for role revocation."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Target user ID")
    revoked_role: str = Field(..., description="Role that was removed")
    remaining_roles: List[str] = Field(default_factory=list, description="Remaining roles held by the user")
    message: str = Field(default="Role successfully revoked.", description="Status message")


# =============================================================================
# Brute-Force Lockout Reset Schemas
# =============================================================================

class UserUnlockRequest(BaseModel):
    """Payload for administrative brute-force lockout reset following identity verification."""
    verification_method: str = Field(..., min_length=3, max_length=64, description="Method used to verify identity (e.g. phone_callback_verified)")
    verification_reference: Optional[str] = Field(default=None, max_length=128, description="External verification or ticket reference")
    reason: Optional[str] = Field(default="Administrative lockout reset following identity verification", max_length=500, description="Justification")


class UserUnlockResponseDTO(BaseModel):
    """Result of an account unlock operation."""
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID = Field(..., description="Target user ID")
    failed_login_attempts: int = Field(default=0, description="Reset failed attempts counter")
    locked_until: Optional[datetime] = Field(default=None, description="Cleared lockout timestamp")
    account_unlocked: bool = Field(default=True, description="True if account is unlocked")
    message: str = Field(default="User account successfully unlocked.", description="Confirmation message")


# =============================================================================
# Platform Settings Schemas
# =============================================================================

class PlatformSettingDTO(BaseModel):
    """Typed platform setting representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Setting unique identifier")
    setting_key: str = Field(..., description="Hierarchical dot-notation key")
    setting_value: str = Field(..., description="Serialized setting value (masked if sensitive)")
    setting_type: str = Field(..., description="Data type: string, integer, boolean, json")
    description: Optional[str] = Field(default=None, description="Human description of setting purpose")
    is_sensitive: bool = Field(default=False, description="Whether value contains confidential credentials")
    updated_by_user_id: Optional[UUID] = Field(default=None, description="Last modifying staff user ID")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")


class PlatformSettingUpdateRequest(BaseModel):
    """Payload for creating or updating a platform setting."""
    setting_value: str = Field(..., description="Raw string value to be cast and persisted")
    setting_type: str = Field(..., pattern="^(string|integer|boolean|json)$", description="Target data type")
    description: Optional[str] = Field(default=None, max_length=1000, description="Setting description")
    is_sensitive: bool = Field(default=False, description="True if value contains confidential secrets")


# =============================================================================
# Platform Announcements Schemas
# =============================================================================

class AnnouncementDTO(BaseModel):
    """Platform announcement banner representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Unique announcement ID")
    title: str = Field(..., description="Announcement headline")
    body: str = Field(..., description="Markdown or text content of announcement")
    announcement_type: str = Field(..., description="Category: info, warning, maintenance, feature")
    target_audience: str = Field(..., description="Target audience: all, professionals, clients, staff")
    is_active: bool = Field(default=True, description="Whether announcement is currently enabled")
    starts_at: datetime = Field(..., description="Banner activation timestamp")
    ends_at: Optional[datetime] = Field(default=None, description="Optional banner deactivation timestamp")
    created_by_user_id: UUID = Field(..., description="Staff creator ID")
    created_at: datetime = Field(..., description="Creation timestamp")


class AnnouncementCreateRequest(BaseModel):
    """Payload for scheduling or broadcasting a platform announcement."""
    title: str = Field(..., min_length=1, max_length=256, description="Announcement headline")
    body: str = Field(..., min_length=1, description="Announcement body")
    announcement_type: str = Field(..., pattern="^(info|warning|maintenance|feature)$", description="Type of announcement")
    target_audience: str = Field(default="all", pattern="^(all|professionals|clients|staff)$", description="Target cohort")
    is_active: bool = Field(default=True, description="Active status")
    starts_at: datetime = Field(..., description="Activation start timestamp")
    ends_at: Optional[datetime] = Field(default=None, description="Deactivation end timestamp (must be > starts_at if provided)")


# =============================================================================
# Administrative Actions Log Schemas
# =============================================================================

class AdministrativeActionDTO(BaseModel):
    """Immutable record of an administrative mutation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Unique action audit ID")
    admin_user_id: UUID = Field(..., description="Staff actor who performed the action")
    action_type: str = Field(..., description="Action verb (e.g. assign_role, update_staff_status)")
    target_type: str = Field(..., description="Target domain entity type (e.g. user, platform_setting)")
    target_id: str = Field(..., description="Target entity identifier")
    description: str = Field(..., description="Human-readable explanation of the action")
    metadata_json: Optional[str] = Field(default=None, description="Contextual JSON diff or sanitized metadata")
    performed_at: datetime = Field(..., description="Timestamp of execution")


# =============================================================================
# Milestone M2: Content Moderation Schemas (Features 11 & 12)
# =============================================================================

class ModerationCaseCreateRequest(BaseModel):
    """Payload for creating a new content moderation case/flag."""
    content_type: str = Field(
        ...,
        pattern="^(programme|lesson|resource|profile)$",
        description="Domain entity type flagged: programme, lesson, resource, profile",
    )
    content_id: UUID = Field(..., description="UUID of the flagged content entity")
    reason: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Factual explanation of alleged policy or clinical violation",
    )
    reported_by_user_id: Optional[UUID] = Field(
        default=None,
        description="Optional reporter user ID if submitted by an authenticated user",
    )


class ModerationActionCreateRequest(BaseModel):
    """Payload for executing a review decision on a moderation case."""
    action_type: str = Field(
        ...,
        pattern="^(approve|reject|unpublish|warn|escalate)$",
        description="Moderation action verb: approve, reject, unpublish, warn, escalate",
    )
    reason: str = Field(
        ...,
        min_length=10,
        max_length=2000,
        description="Documented operational justification for the decision",
    )
    curriculum_remediation_required: bool = Field(
        default=False,
        description="Flag indicating whether creator must edit lessons before resubmission",
    )


class ModerationActionDTO(BaseModel):
    """Immutable audit entry for a moderation action taken by a moderator."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Unique action ID")
    case_id: UUID = Field(..., description="Associated moderation case ID")
    moderator_user_id: UUID = Field(..., description="Staff moderator user ID")
    action_type: str = Field(..., description="Action verb executed")
    reason: str = Field(..., description="Decision justification")
    performed_at: datetime = Field(..., description="UTC timestamp of execution")


class ModerationCaseDTO(BaseModel):
    """Summary DTO representing a content moderation case in queue listings."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Unique moderation case ID")
    case_reference: str = Field(..., description="Unique collision-resistant reference (e.g. MOD-20261112-A1B2)")
    content_type: str = Field(..., description="Flagged entity type: programme, lesson, resource, profile")
    content_id: UUID = Field(..., description="Flagged content UUID")
    reason: str = Field(..., description="Initial reporting reason")
    reported_by_user_id: Optional[UUID] = Field(default=None, description="Reporter user ID")
    status: str = Field(..., description="Status: pending_review, under_review, approved, rejected, removed")
    actions_count: int = Field(default=0, description="Count of moderation actions taken")
    current_reviewer_user_id: Optional[UUID] = Field(default=None, description="Moderator currently reviewing case")
    created_at: datetime = Field(..., description="Case intake timestamp")
    updated_at: datetime = Field(..., description="Last record update timestamp")


class ModerationCaseDetailDTO(BaseModel):
    """Comprehensive moderation case detail including resolved entity snapshot and review history."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID = Field(..., description="Unique moderation case ID")
    case_reference: str = Field(..., description="Unique case reference")
    content_type: str = Field(..., description="Flagged entity type")
    content_id: UUID = Field(..., description="Flagged content UUID")
    reason: str = Field(..., description="Initial reporting reason")
    reported_by_user_id: Optional[UUID] = Field(default=None, description="Reporter user ID")
    status: str = Field(..., description="Status: pending_review, under_review, approved, rejected, removed")
    current_reviewer_user_id: Optional[UUID] = Field(default=None, description="Moderator currently reviewing case")
    content_metadata: Optional[Dict[str, Any]] = Field(default=None, description="Resolved content entity preview")
    actions: List[ModerationActionDTO] = Field(default_factory=list, description="Chronological review action history")
    created_at: datetime = Field(..., description="Case intake timestamp")
    updated_at: datetime = Field(..., description="Last record update timestamp")


class ModerationCaseClaimResponseDTO(BaseModel):
    """Result payload when a moderator claims a case for review."""
    model_config = ConfigDict(from_attributes=True)

    case_id: UUID = Field(..., description="Moderation case ID")
    case_reference: str = Field(..., description="Case reference code")
    previous_status: str = Field(..., description="Status prior to claim")
    current_status: str = Field(default="under_review", description="New status ('under_review')")
    claimed_by_user_id: UUID = Field(..., description="Moderator user ID")
    claimed_at: datetime = Field(..., description="Claim timestamp")
    message: str = Field(default="Moderation case successfully claimed for review.")


# =============================================================================
# Milestone M2: Feature 13 Programme Suspension & Takedown Schemas
# =============================================================================

class ProgrammeTakedownRequest(BaseModel):
    """Request payload for canonical programme takedown alias (Doc 12 §3.2)."""
    action: str = Field(default="unpublish", pattern="^unpublish$", description="Action verb")
    reason_category: str = Field(..., min_length=3, max_length=64, description="Violation category")
    moderator_notes: str = Field(..., min_length=10, max_length=2000, description="Detailed takedown notes")
    allow_existing_learners_access: bool = Field(default=True, description="Preserve enrolled learner access")


class ProgrammeTakedownResponseDTO(BaseModel):
    """Response payload for canonical programme takedown alias (Doc 12 §3.2)."""
    model_config = ConfigDict(from_attributes=True)

    programme_id: UUID = Field(..., description="Target programme UUID")
    previous_status: str = Field(..., description="Status before takedown")
    current_status: str = Field(..., description="New publication status ('suspended')")
    hierarchy_preserved: bool = Field(default=True, description="True indicating modules/lessons preserved")
    modules_count: int = Field(..., description="Number of modules preserved intact")
    lessons_count: int = Field(..., description="Number of lessons preserved intact")
    takedown_timestamp: datetime = Field(..., description="Takedown execution timestamp")


class ProgrammeSuspensionRequest(BaseModel):
    """Request payload for suspending programme publication."""
    reason: str = Field(..., min_length=10, max_length=2000, description="Mandatory factual justification")
    reason_category: Optional[str] = Field(
        default="unsubstantiated_clinical_claims",
        description="Categorization: unsubstantiated_clinical_claims, copyright_infringement, inappropriate_content, regulatory_non_compliance",
    )
    moderator_notes: Optional[str] = Field(default=None, max_length=2000)
    case_id: Optional[UUID] = Field(default=None, description="Linked ModerationCase UUID if applicable")
    allow_existing_learners_access: bool = Field(default=True, description="Strictly preserved learner continuity")
    curriculum_remediation_required: bool = Field(default=False)


class ProgrammeReinstatementRequest(BaseModel):
    """Request payload for reinstating suspended programme."""
    reason: str = Field(..., min_length=10, max_length=2000, description="Reinstatement rationale")
    case_id: Optional[UUID] = Field(default=None, description="Linked ModerationCase UUID")
    verification_notes: Optional[str] = Field(default=None, max_length=2000)


class ProgrammeModerationResponseDTO(BaseModel):
    """Response payload for programme suspension or reinstatement."""
    model_config = ConfigDict(from_attributes=True)

    programme_id: UUID
    slug: str
    previous_status: str
    current_status: str
    hierarchy_preserved: bool = True
    modules_count: int
    lessons_count: int
    action_timestamp: datetime
    moderator_user_id: UUID
    case_id: Optional[UUID] = None
    administrative_action_id: Optional[UUID] = None
    message: str


# =============================================================================
# Milestone M2: Feature 14 & 15 Professional Practice Suspension & Guardrail Schemas
# =============================================================================

class ProfessionalPracticeSuspensionRequest(BaseModel):
    """Payload for suspending a practitioner's clinical authorization."""
    reason: str = Field(
        ..., min_length=10, max_length=2000,
        description="Factual regulatory/administrative justification for practice suspension."
    )
    disciplinary_reference: Optional[str] = Field(
        default=None, max_length=64,
        description="Linked statutory board order (KMPDC/KCPA) or internal complaint reference."
    )
    notify_practitioner: bool = Field(
        default=True,
        description="Whether to dispatch an immediate transactional notification."
    )


class ProfessionalPracticeReinstateRequest(BaseModel):
    """Payload for reinstating a suspended practitioner after compliance review."""
    reason: str = Field(
        ..., min_length=10, max_length=2000,
        description="Justification and clearance evidence for practice reinstatement."
    )
    clearance_reference: Optional[str] = Field(
        default=None, max_length=64,
        description="Board clearance certificate or disciplinary resolution ID."
    )


class ProfessionalPracticeStatusResponseDTO(BaseModel):
    """Response DTO confirming decoupled practice status mutation."""
    model_config = ConfigDict(from_attributes=True)

    profile_id: UUID = Field(..., description="Target professional profile ID")
    user_id: UUID = Field(..., description="Underlying user ID")
    professional_title: str = Field(..., description="Practitioner clinical title")
    is_published: bool = Field(..., description="Public directory visibility (False when suspended)")
    authorization_status: str = Field(..., description="Authorization status: authorized, suspended, revoked, expired")
    user_account_status: str = Field(..., description="User identity account status (strictly 'active')")
    user_access_preserved: Dict[str, bool] = Field(
        default_factory=lambda: {"learner_courses_active": True, "personal_therapy_active": True},
        description="Explicit confirmation of preserved learner and client access."
    )
    action_timestamp: datetime = Field(..., description="Timestamp of administrative action")
    message: str = Field(..., description="Human-readable outcome description")


class RefundRecommendedSignal(BaseModel):
    """Cross-domain domain signal emitted when moderation/complaints recommend financial remedy."""
    signal_id: UUID = Field(default_factory=uuid.uuid4)
    source_domain: str = "administration"
    complaint_id: Optional[UUID] = None
    moderation_case_id: Optional[UUID] = None
    booking_id: Optional[UUID] = None
    client_user_id: UUID = Field(..., description="Recipient client user ID for refund")
    amount: Decimal = Field(..., gt=0, description="Refund restitution amount")
    currency: str = Field(default="KES", min_length=3, max_length=3)
    reason: str = Field(..., min_length=10, max_length=1000, description="Financial restitution rationale")
    recommended_by_user_id: UUID = Field(..., description="Acting administrative officer ID")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# =============================================================================
# Milestone M3: Support Ticket Schemas (Features 16–18)
# =============================================================================

class SupportTicketCreateRequest(BaseModel):
    """Payload for submitting a new support inquiry."""
    category: str = Field(
        ..., min_length=3, max_length=64,
        description="Inquiry category: technical_telehealth, billing, booking, account, course, general"
    )
    priority: Literal["low", "medium", "high", "urgent"] = Field(
        default="medium", description="Operational priority level"
    )
    subject: str = Field(
        ..., min_length=3, max_length=256, description="Concise inquiry subject"
    )
    description: str = Field(
        ..., min_length=5, max_length=5000, description="Comprehensive description of the issue"
    )
    booking_id: Optional[UUID] = Field(
        default=None, description="Optional linked booking UUID for session/consultation inquiries"
    )


class TicketMessageCreateRequest(BaseModel):
    """Payload for appending a threaded response or internal annotation."""
    message_body: str = Field(
        ..., min_length=1, max_length=10000, description="Message content"
    )
    is_internal_note: bool = Field(
        default=False, description="Set True for confidential staff-only annotations (Staff only)"
    )


class TicketAssignmentRequest(BaseModel):
    """Payload for assigning a ticket to a support staff member."""
    agent_user_id: UUID = Field(
        ..., description="Target staff user UUID (must have support_agent or platform_admin role)"
    )


class TicketStatusUpdateRequest(BaseModel):
    """Payload for transitioning ticket lifecycle status."""
    status: Literal["open", "in_progress", "awaiting_user", "resolved", "closed"] = Field(
        ..., description="Target status"
    )
    resolution_notes: Optional[str] = Field(
        default=None, min_length=5, max_length=2000,
        description="Mandatory resolution findings when transitioning to resolved status"
    )


class TicketMessageDTO(BaseModel):
    """Thread message representation."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    sender_user_id: UUID
    sender_name: Optional[str] = None
    sender_role: Optional[str] = None
    message_body: str
    is_internal_note: bool
    created_at: datetime


class TicketAssignmentDTO(BaseModel):
    """Ticket assignment audit record."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    agent_user_id: UUID
    agent_name: Optional[str] = None
    assigned_by_user_id: UUID
    is_active: bool
    assigned_at: datetime


class SupportTicketDTO(BaseModel):
    """Support ticket summary with dynamically computed SLAs."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_reference: str
    reporter_user_id: UUID
    category: str
    priority: str
    subject: str
    description: str
    status: str
    resolution_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None

    # Dynamic SLA metrics
    sla_target_hours: int = 24
    first_response_due_at: Optional[datetime] = None
    resolution_due_at: Optional[datetime] = None
    is_sla_breached: bool = False
    sla_status: str = "within_sla"  # "within_sla", "approaching_breach", "breached"
    time_remaining_seconds: int = 0


class SupportTicketDetailDTO(SupportTicketDTO):
    """Comprehensive ticket detail including message thread and active assignment."""
    messages: List[TicketMessageDTO] = Field(default_factory=list)
    active_assignment: Optional[TicketAssignmentDTO] = None
    assignment_history: List[TicketAssignmentDTO] = Field(default_factory=list)


# =============================================================================
# Milestone M3: Formal Complaints & Disciplinary Sanctions (Features 19–20)
# =============================================================================

class ComplaintCreateRequest(BaseModel):
    """Payload for lodging a formal complaint against a participant."""
    respondent_user_id: UUID = Field(
        ..., description="UUID of user or professional accused of misconduct."
    )
    complaint_category: str = Field(
        ..., min_length=3, max_length=64, description="Canonical complaint category."
    )
    description: str = Field(
        ..., min_length=10, max_length=10000,
        description="Factual narrative of grievance, dates, and observed violations."
    )
    evidence_attachments: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional list of storage references or pre-signed evidence URLs."
    )
    complainant_user_id: Optional[UUID] = Field(
        default=None,
        description="Optional explicit complainant ID (defaults to authenticated principal ID)."
    )


class ComplaintReviewCreateRequest(BaseModel):
    """Payload for recording an investigative review or disciplinary sanction."""
    action_taken: str = Field(
        ..., min_length=3, max_length=64, description="Action verb or disciplinary sanction type."
    )
    notes: str = Field(
        ..., min_length=5, max_length=5000,
        description="Investigative findings, rationale, respondent submissions, or remediation orders."
    )


class ComplaintStatusUpdateRequest(BaseModel):
    """Payload for mutating complaint lifecycle status."""
    status: str = Field(
        ..., description="Target lifecycle state (submitted, under_review, escalated, resolved, dismissed)."
    )
    resolution_notes: Optional[str] = Field(
        default=None, max_length=2000,
        description="Mandatory formal closing or dismissal statement when resolving or dismissing."
    )


class ComplaintDTO(BaseModel):
    """Standard representation of a complaint entity."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    complaint_reference: str
    complainant_user_id: UUID
    respondent_user_id: UUID
    complaint_category: str
    description: str
    status: str
    resolution_notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    resolved_at: Optional[datetime] = None


class ComplaintReviewDTO(BaseModel):
    """Standard representation of a complaint review entry."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    complaint_id: UUID
    reviewer_user_id: UUID
    action_taken: str
    notes: str
    reviewed_at: datetime


class ComplaintDetailDTO(ComplaintDTO):
    """Detailed complaint representation including review history."""
    reviews: List[ComplaintReviewDTO] = Field(default_factory=list)


class ComplaintRefundRecommendationRequest(BaseModel):
    """Payload for recommending a financial restitution refund via Group E."""
    amount: Decimal = Field(..., gt=0, description="Refund restitution amount in KES")
    currency: str = Field(default="KES", min_length=3, max_length=3)
    reason: str = Field(..., min_length=10, max_length=1000, description="Financial restitution rationale")
    booking_id: Optional[UUID] = Field(default=None, description="Optional associated booking ID")


class ComplaintPracticeSuspensionRequest(BaseModel):
    """Payload for executing a practitioner practice suspension referral."""
    reason: str = Field(..., min_length=10, max_length=2000, description="Clinical/regulatory justification")


# =============================================================================
# Milestone M3: Isolated Safeguarding Boundary (Features 21–25)
# =============================================================================

class SafeguardingCaseCreateRequest(BaseModel):
    """Payload for opening a new safeguarding case."""
    affected_user_id: UUID = Field(..., description="UUID of vulnerable client or participant")
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"] = Field(...)
    incident_category: str = Field(..., min_length=3, max_length=64, description="E.g. suicidal_ideation, minor_abuse")
    summary: str = Field(..., min_length=10, max_length=5000, description="Factual clinical/incident summary")
    reporter_user_id: Optional[UUID] = None


class SafeguardingCaseUpdateRequest(BaseModel):
    """Payload for updating case status, risk level, or resolution notes."""
    status: Optional[Literal["opened", "under_investigation", "escalated", "resolved", "closed"]] = None
    risk_level: Optional[Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"]] = None
    resolution_notes: Optional[str] = Field(default=None, max_length=5000)


class SafeguardingAssignmentRequest(BaseModel):
    """Payload for assigning or reassigning an officer to a case."""
    officer_user_id: UUID = Field(..., description="UUID of certified safeguarding officer")
    role_in_case: str = Field(default="lead_officer", description="lead_officer, investigator, peer_reviewer")


class SafeguardingAssignmentDTO(BaseModel):
    """Assignment metadata DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    officer_user_id: UUID
    assigned_by_user_id: UUID
    role_in_case: str
    is_active: bool
    assigned_at: datetime


class SafeguardingEvidenceCreateRequest(BaseModel):
    """Payload for registering private evidence and requesting presigned upload URL."""
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=100)
    file_size_bytes: int = Field(..., gt=0, le=524_288_000, description="Max 500 MB")
    sha256_checksum: Optional[str] = Field(default=None, max_length=64, description="Hex-encoded SHA-256")
    description: str = Field(..., min_length=5, max_length=1000)
    access_reason: str = Field(..., min_length=10, max_length=500, description="Mandatory audit justification >=10 chars")


class SafeguardingEvidenceDTO(BaseModel):
    """Evidence metadata response DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    storage_ref: str
    description: str
    mime_type: str
    file_size_bytes: int
    sha256_checksum: Optional[str] = None
    uploaded_by_user_id: UUID
    uploaded_at: datetime
    upload_url: Optional[str] = None
    download_url: Optional[str] = None


class SafeguardingEventCreateRequest(BaseModel):
    """Payload for appending an immutable chronological timeline event."""
    event_type: str = Field(..., min_length=3, max_length=64)
    details: str = Field(..., min_length=5, max_length=5000)


class SafeguardingEventDTO(BaseModel):
    """Timeline event response DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    event_type: str
    actor_user_id: UUID
    details: str
    occurred_at: datetime


class StatutoryEscalationRequest(BaseModel):
    """Payload for reporting case to statutory external authorities."""
    agency_name: str = Field(..., description="E.g. Childline Kenya 116, National Police Service, KMPDC")
    incident_report_ref: str = Field(..., description="External agency tracking / blotter reference")
    statutory_mandate: str = Field(default="Kenya Children Act 2022 Section 21", description="Legal basis")
    notes: str = Field(..., min_length=10, max_length=2000)


class CrisisInterventionRequest(BaseModel):
    """Payload for documenting immediate emergency crisis intervention."""
    intervention_type: str = Field(..., description="E.g. emergency_services_dispatched, welfare_check")
    details: str = Field(..., min_length=10, max_length=2000)


class SafeguardingCaseDTO(BaseModel):
    """Confidential full case detail DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_reference: str
    affected_user_id: UUID
    reporter_user_id: Optional[UUID] = None
    risk_level: str
    incident_category: str
    summary: str
    status: str
    resolution_notes: Optional[str] = None
    opened_at: datetime
    closed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    assignments: List[SafeguardingAssignmentDTO] = Field(default_factory=list)
    evidence_items: List[SafeguardingEvidenceDTO] = Field(default_factory=list)
    events: List[SafeguardingEventDTO] = Field(default_factory=list)


class TicketBlindEscalationRequest(BaseModel):
    """Request payload for escalating a support ticket to safeguarding."""
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"] = Field(
        default="high_risk", description="Assessed risk level"
    )
    incident_category: str = Field(default="crisis", min_length=3, max_length=64)
    escalation_notes: str = Field(..., min_length=10, max_length=2000)


class TicketBlindEscalationResponseDTO(BaseModel):
    """Response returned to support agent withholding safeguarding case details."""
    escalation_successful: bool = True
    ticket_id: UUID
    ticket_status: str = "closed"
    hold_placed: bool = True
    message: str = (
        "Ticket contents sanitized and transferred to Safeguarding Unit. "
        "Local ticket access terminated."
    )


# =============================================================================
# Milestone M5: Audit, Privacy, DSR & Retention Governance Schemas (Features 32–40)
# =============================================================================

class PrivacyNoticeVersionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version_label: str
    content: str
    effective_date: datetime
    is_active: bool
    created_at: datetime


class PrivacyNoticeCreateRequest(BaseModel):
    version_label: str = Field(..., max_length=32, description="Unique version label e.g. 2026.1-DPA")
    content: str = Field(..., min_length=10, description="Full statutory policy text")
    effective_date: Optional[datetime] = None
    is_active: bool = True


class PrivacyAcknowledgementDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    notice_version_id: UUID
    acknowledged_at: datetime
    ip_address: str


class DataRetentionHoldDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    hold_reference: str
    hold_type: str
    target_entity_type: str
    target_entity_id: UUID
    reason: str
    placed_by_user_id: UUID
    placed_at: datetime
    released_by_user_id: Optional[UUID] = None
    released_at: Optional[datetime] = None
    is_active: bool


class DataRetentionHoldCreateRequest(BaseModel):
    hold_type: Literal["legal_hold", "safeguarding_hold", "regulatory_hold"]
    target_entity_type: str = Field(default="user", max_length=64)
    target_entity_id: UUID
    reason: str = Field(..., min_length=10, max_length=1000)


class DataRetentionHoldReleaseRequest(BaseModel):
    release_justification: str = Field(..., min_length=10, max_length=1000)


class DataSubjectRequestEventDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    request_id: UUID
    actor_user_id: UUID
    event_type: str
    notes: str
    occurred_at: datetime


class DataSubjectRequestDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    request_reference: str
    user_id: UUID
    request_type: str
    status: str
    rejection_reason: Optional[str] = None
    deadline_date: date
    requested_at: datetime
    completed_at: Optional[datetime] = None
    events: List[DataSubjectRequestEventDTO] = Field(default_factory=list)


class DataSubjectRequestCreateRequest(BaseModel):
    request_type: Literal["access", "erasure", "rectification", "restriction", "portability"]
    user_id: Optional[UUID] = None  # Admin can submit on behalf; client defaults to self
    details: Optional[str] = None


class DataSubjectRequestStatusUpdateRequest(BaseModel):
    status: Literal["received", "verifying_identity", "in_progress", "completed", "rejected"]
    notes: str = Field(..., min_length=5, max_length=1000)
    rejection_reason: Optional[str] = None


class AccountErasureExecutionResponseDTO(BaseModel):
    dsr_id: UUID
    user_id: UUID
    account_status: str
    email_anonymized: str
    sessions_revoked: int
    lifecycle_event_id: UUID
    message: str = "Lawful account pseudonymization completed successfully."


class AuditEventDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    event_type: str
    actor_user_id: Optional[UUID] = None
    actor_role: str
    action: str
    resource_type: str
    resource_id: str
    outcome: str
    correlation_id: UUID
    ip_address: str
    user_agent: Optional[str] = None
    metadata_json: Optional[str] = None
    created_at: datetime


class AuditChainVerificationResponseDTO(BaseModel):
    verified: bool
    events_checked: int
    latest_hash: Optional[str] = None
    broken_link_id: Optional[UUID] = None
    message: str



