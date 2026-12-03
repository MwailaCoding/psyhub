"""Administration & Staff Governance Route Handlers (Milestone M1).

Exposes all M1 administrative endpoints, canonical aliases, strict least-privilege
route guards, and typed response envelopes.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import (
    get_current_principal,
    require_active_principal,
)
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import paginated_response, success_response
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.response import PaginatedResponse, StandardResponse
from backend.app.core.exceptions import AuthorizationError, PermissionDeniedError
from backend.app.modules.administration.moderation_service import moderation_service
from backend.app.modules.administration.safeguarding_router import safeguarding_router
from backend.app.modules.administration.safeguarding_service import safeguarding_service
from backend.app.modules.administration.schemas import (
    AdministrativeActionDTO,
    AnnouncementCreateRequest,
    AnnouncementDTO,
    ComplaintCreateRequest,
    ComplaintDetailDTO,
    ComplaintDTO,
    ComplaintPracticeSuspensionRequest,
    ComplaintRefundRecommendationRequest,
    ComplaintReviewCreateRequest,
    ComplaintReviewDTO,
    ComplaintStatusUpdateRequest,
    ModerationActionCreateRequest,
    ModerationActionDTO,
    ModerationCaseClaimResponseDTO,
    ModerationCaseCreateRequest,
    ModerationCaseDetailDTO,
    ModerationCaseDTO,
    PlatformSettingDTO,
    PlatformSettingUpdateRequest,
    ProfessionalPracticeReinstateRequest,
    ProfessionalPracticeStatusResponseDTO,
    ProfessionalPracticeSuspensionRequest,
    ProgrammeModerationResponseDTO,
    ProgrammeReinstatementRequest,
    ProgrammeSuspensionRequest,
    ProgrammeTakedownRequest,
    ProgrammeTakedownResponseDTO,
    RefundRecommendedSignal,
    StaffCreateRequest,
    StaffDetailDTO,
    StaffMemberDTO,
    StaffRoleAssignRequest,
    StaffRoleAssignmentDTO,
    StaffRoleRevocationDTO,
    StaffStatusUpdateRequest,
    StaffStatusUpdateResponseDTO,
    SupportTicketCreateRequest,
    SupportTicketDetailDTO,
    SupportTicketDTO,
    TicketAssignmentDTO,
    TicketAssignmentRequest,
    TicketBlindEscalationRequest,
    TicketBlindEscalationResponseDTO,
    TicketMessageCreateRequest,
    TicketMessageDTO,
    TicketStatusUpdateRequest,
    UserUnlockRequest,
    UserUnlockResponseDTO,
    AccountErasureExecutionResponseDTO,
    AuditChainVerificationResponseDTO,
    AuditEventDTO,
    DataRetentionHoldCreateRequest,
    DataRetentionHoldDTO,
    DataRetentionHoldReleaseRequest,
    DataSubjectRequestCreateRequest,
    DataSubjectRequestDTO,
    DataSubjectRequestStatusUpdateRequest,
    PrivacyAcknowledgementDTO,
    PrivacyNoticeCreateRequest,
    PrivacyNoticeVersionDTO,
)
from backend.app.modules.administration.privacy_service import privacy_service
from backend.app.modules.administration.service import administration_service
from psychhub_db.models.identity import User


# Primary administration router (/api/v1/administration)
router = APIRouter(prefix="/administration", tags=["Platform Operations & Staff Governance"])

# Canonical alias router (/api/v1/admin) for 100% specification compatibility
admin_alias_router = APIRouter(prefix="/admin", tags=["Platform Operations & Staff Governance (Aliases)"])

# Support operations router (/api/v1/support)
support_router = APIRouter(prefix="/support", tags=["Support Operations & Ticketing"])


def require_admin_roles(*allowed_roles: str) -> Callable[..., AuthenticatedPrincipal]:
    """Strict least-privilege route guard requiring explicit operational role(s).

    Bars monolithic superadmin bypasses; requires authenticated active principal.
    """
    roles_list = list(allowed_roles)

    def _guard(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        if not any(principal.has_role(r) for r in roles_list):
            raise AuthorizationError(
                code="FORBIDDEN",
                message=f"Operation requires one of operational roles: {roles_list}",
            )
        return principal

    return _guard


# =============================================================================
# Feature 1, 2, 3: Staff Management & Directory Query
# =============================================================================

@router.get(
    "/staff",
    response_model=PaginatedResponse[StaffMemberDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve paginated list of staff members with role, status, and search filters",
)
def list_staff(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    role: Optional[str] = Query(None, description="Filter staff by assigned operational role"),
    status: Optional[str] = Query(None, pattern="^(pending_verification|active|suspended|deactivated)$", description="Filter by account status"),
    search: Optional[str] = Query(None, max_length=100, description="Search term for email or name"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin", "compliance_officer")),
):
    items, total = administration_service.list_staff(
        db=db,
        page=page,
        page_size=page_size,
        role=role,
        account_status=status,
        search=search,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/staff",
    response_model=StandardResponse[StaffMemberDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Provision a central user account with staff profile and assigned operational role(s)",
)
def create_staff(
    payload: StaffCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    staff_member = administration_service.create_staff(
        db=db,
        payload=payload,
        principal=principal,
    )
    return success_response(data=staff_member, status_code=status.HTTP_201_CREATED)


@router.get(
    "/staff/{user_id}",
    response_model=StandardResponse[StaffDetailDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve complete staff profile, assigned roles with metadata, and status history",
)
def get_staff_detail(
    user_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin", "compliance_officer")),
):
    detail = administration_service.get_staff_detail(db=db, user_id=user_id)
    return success_response(data=detail)


# =============================================================================
# Feature 4 & 5: Staff Lifecycle Management & Immediate Session Revocation
# =============================================================================

@router.put(
    "/staff/{user_id}/status",
    response_model=StandardResponse[StaffStatusUpdateResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Mutate account status with immediate server-side session killswitch",
)
def update_staff_status(
    user_id: UUID,
    payload: StaffStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    result = administration_service.update_staff_status(
        db=db,
        user_id=user_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


@admin_alias_router.patch(
    "/users/{user_id}/status",
    response_model=StandardResponse[StaffStatusUpdateResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical alias for user status mutation",
)
def patch_user_status_alias(
    user_id: UUID,
    payload: StaffStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    return update_staff_status(user_id=user_id, payload=payload, db=db, principal=principal)


# =============================================================================
# Feature 6: Operational Role Assignment & Revocation (Anti-Self-Elevation)
# =============================================================================

@router.post(
    "/staff/{user_id}/roles",
    response_model=StandardResponse[StaffRoleAssignmentDTO],
    status_code=status.HTTP_200_OK,
    summary="Grant operational role to user with anti-self-elevation and superadmin deprecation guards",
)
def assign_staff_role(
    user_id: UUID,
    payload: StaffRoleAssignRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    result = administration_service.assign_role(
        db=db,
        user_id=user_id,
        role_name=payload.role_name,
        principal=principal,
    )
    return success_response(data=result)


@router.delete(
    "/staff/{user_id}/roles/{role_name}",
    response_model=StandardResponse[StaffRoleRevocationDTO],
    status_code=status.HTTP_200_OK,
    summary="Revoke assigned operational role from staff member",
)
def revoke_staff_role(
    user_id: UUID,
    role_name: str,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    result = administration_service.revoke_role(
        db=db,
        user_id=user_id,
        role_name=role_name,
        principal=principal,
    )
    return success_response(data=result)


# =============================================================================
# Feature 7: Brute-Force Lockout Reset / Account Unlock
# =============================================================================

@router.post(
    "/users/{user_id}/unlock",
    response_model=StandardResponse[UserUnlockResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Reset consecutive failed login attempts and unlock user account",
)
def unlock_user_account(
    user_id: UUID,
    payload: UserUnlockRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin", "support_agent")),
):
    result = administration_service.unlock_user(
        db=db,
        user_id=user_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


@admin_alias_router.post(
    "/users/{user_id}/reset-lockout",
    response_model=StandardResponse[UserUnlockResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical alias for brute-force lockout reset",
)
def reset_lockout_alias(
    user_id: UUID,
    payload: UserUnlockRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin", "support_agent")),
):
    return unlock_user_account(user_id=user_id, payload=payload, db=db, principal=principal)


# =============================================================================
# Feature 8: Platform Configuration Settings
# =============================================================================

@router.get(
    "/platform-settings",
    response_model=StandardResponse[List[PlatformSettingDTO]],
    status_code=status.HTTP_200_OK,
    summary="Inspect typed platform configuration store with automatic secret masking",
)
def list_platform_settings(
    setting_type: Optional[str] = Query(None, pattern="^(string|integer|boolean|json)$", description="Filter by data type"),
    prefix: Optional[str] = Query(None, max_length=64, description="Key prefix filter"),
    include_sensitive: bool = Query(False, description="Whether to include unmasked secrets (requires admin)"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("platform_admin", "compliance_officer", "financial_controller")
    ),
):
    # Only platform_admin may request unmasked sensitive values
    allow_unmasked = include_sensitive and principal.has_role("platform_admin")
    items = administration_service.list_settings(
        db=db,
        setting_type=setting_type,
        prefix=prefix,
        include_sensitive=allow_unmasked,
    )
    return success_response(data=items)


@admin_alias_router.get(
    "/settings",
    response_model=StandardResponse[List[PlatformSettingDTO]],
    status_code=status.HTTP_200_OK,
    summary="Canonical alias for platform settings listing",
)
def list_settings_alias(
    setting_type: Optional[str] = Query(None, pattern="^(string|integer|boolean|json)$"),
    prefix: Optional[str] = Query(None, max_length=64),
    include_sensitive: bool = Query(False),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("platform_admin", "compliance_officer", "financial_controller")
    ),
):
    return list_platform_settings(
        setting_type=setting_type,
        prefix=prefix,
        include_sensitive=include_sensitive,
        db=db,
        principal=principal,
    )


@router.put(
    "/platform-settings/{setting_key}",
    response_model=StandardResponse[PlatformSettingDTO],
    status_code=status.HTTP_200_OK,
    summary="Update or insert typed setting with strict type validation and secret preservation",
)
def update_platform_setting(
    setting_key: str,
    payload: PlatformSettingUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    result = administration_service.update_setting(
        db=db,
        setting_key=setting_key,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


@admin_alias_router.put(
    "/settings/{setting_key}",
    response_model=StandardResponse[PlatformSettingDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical alias for setting update/upsert",
)
def update_setting_alias(
    setting_key: str,
    payload: PlatformSettingUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    return update_platform_setting(
        setting_key=setting_key,
        payload=payload,
        db=db,
        principal=principal,
    )


# =============================================================================
# Feature 9: Platform Announcements Engine
# =============================================================================

@router.get(
    "/announcements",
    response_model=PaginatedResponse[AnnouncementDTO],
    status_code=status.HTTP_200_OK,
    summary="List all platform announcements for administration",
)
def list_announcements_admin(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    announcement_type: Optional[str] = Query(None, pattern="^(info|warning|maintenance|feature)$"),
    target_audience: Optional[str] = Query(None, pattern="^(all|professionals|clients|staff)$"),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    items, total = administration_service.list_announcements(
        db=db,
        page=page,
        page_size=page_size,
        announcement_type=announcement_type,
        target_audience=target_audience,
        is_active=is_active,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/announcements/active",
    response_model=StandardResponse[List[AnnouncementDTO]],
    status_code=status.HTTP_200_OK,
    summary="Query active announcements for callers filtered by cohort and active time window",
)
def list_active_announcements(
    request: Request,
    cohort: str = Query("all", pattern="^(all|professionals|clients|staff)$"),
    db: Session = Depends(get_db),
):
    if cohort == "staff":
        from backend.app.api.dependencies.auth import get_current_principal
        from backend.app.modules.administration.service import OPERATIONAL_STAFF_ROLES

        principal = get_current_principal(
            request=request,
            authorization=request.headers.get("authorization"),
            db=db,
        )
        if not any(principal.has_role(r) for r in OPERATIONAL_STAFF_ROLES):
            raise PermissionDeniedError("Staff cohort announcements require operational staff privileges.")

    items = administration_service.list_active_announcements(db=db, user_cohort=cohort)
    return success_response(data=items)


@router.post(
    "/announcements",
    response_model=StandardResponse[AnnouncementDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create and schedule a platform broadcast announcement",
)
def create_announcement(
    payload: AnnouncementCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_admin_roles("platform_admin")),
):
    result = administration_service.create_announcement(
        db=db,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result, status_code=status.HTTP_201_CREATED)


# =============================================================================
# Feature 10: Administrative Actions Logging
# =============================================================================

@router.get(
    "/actions",
    response_model=PaginatedResponse[AdministrativeActionDTO],
    status_code=status.HTTP_200_OK,
    summary="Query immutable audit log of administrative actions with index-backed filters",
)
def list_administrative_actions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    admin_user_id: Optional[UUID] = Query(None, description="Acting staff user ID"),
    action_type: Optional[str] = Query(None, max_length=64, description="Action verb filter"),
    target_type: Optional[str] = Query(None, max_length=64, description="Target entity domain filter"),
    target_id: Optional[str] = Query(None, max_length=128, description="Target entity ID filter"),
    from_date: Optional[datetime] = Query(None, description="Range start filter"),
    to_date: Optional[datetime] = Query(None, description="Range end filter"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("platform_admin", "compliance_officer")
    ),
):
    items, total = administration_service.list_administrative_actions(
        db=db,
        page=page,
        page_size=page_size,
        admin_user_id=admin_user_id,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        from_date=from_date,
        to_date=to_date,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


# =============================================================================
# Milestone M2: Content Moderation Endpoints (Features 11 & 12)
# =============================================================================

@router.post(
    "/moderation/cases",
    response_model=StandardResponse[ModerationCaseDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a new content moderation case/flag",
)
@admin_alias_router.post(
    "/moderation/cases",
    response_model=StandardResponse[ModerationCaseDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_moderation_case(
    payload: ModerationCaseCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    case = moderation_service.create_case(db=db, payload=payload, reporter_id=principal.id)
    return success_response(data=case, status_code=status.HTTP_201_CREATED)


@router.get(
    "/moderation/cases",
    response_model=PaginatedResponse[ModerationCaseDTO],
    status_code=status.HTTP_200_OK,
    summary="Query paginated content moderation queue with status and content_type filters",
)
@admin_alias_router.get(
    "/moderation/cases",
    response_model=PaginatedResponse[ModerationCaseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_moderation_cases(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", pattern="^(pending_review|under_review|approved|rejected|removed)$"),
    content_type: Optional[str] = Query(None, pattern="^(programme|lesson|resource|profile)$"),
    content_id: Optional[UUID] = Query(None, description="Filter by flagged content UUID"),
    search: Optional[str] = Query(None, max_length=100, description="Search term for reference or reason"),
    from_date: Optional[datetime] = Query(None, description="Start date filter"),
    to_date: Optional[datetime] = Query(None, description="End date filter"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    items, total = moderation_service.list_cases(
        db=db,
        page=page,
        page_size=page_size,
        status=status_filter,
        content_type=content_type,
        content_id=content_id,
        search=search,
        from_date=from_date,
        to_date=to_date,
    )
    return paginated_response(items=items, total_items=total, page=page, page_size=page_size)


@router.get(
    "/moderation/cases/{case_id}",
    response_model=StandardResponse[ModerationCaseDetailDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve moderation case detail with resolved entity snapshot and review actions",
)
@admin_alias_router.get(
    "/moderation/cases/{case_id}",
    response_model=StandardResponse[ModerationCaseDetailDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_moderation_case_detail(
    case_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    detail = moderation_service.get_case_detail(db=db, case_id=case_id)
    return success_response(data=detail)


@router.post(
    "/moderation/cases/{case_id}/claim",
    response_model=StandardResponse[ModerationCaseClaimResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Claim a pending moderation case for review, locking it and transitioning to under_review",
)
@admin_alias_router.post(
    "/moderation/cases/{case_id}/claim",
    response_model=StandardResponse[ModerationCaseClaimResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def claim_moderation_case(
    case_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    result = moderation_service.claim_case(db=db, case_id=case_id, principal=principal)
    return success_response(data=result)


@router.post(
    "/moderation/cases/{case_id}/actions",
    response_model=StandardResponse[ModerationActionDTO],
    status_code=status.HTTP_200_OK,
    summary="Record attributable review decision (approve, reject, unpublish, warn, escalate)",
)
@admin_alias_router.post(
    "/moderation/cases/{case_id}/actions",
    response_model=StandardResponse[ModerationActionDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def execute_moderation_action(
    case_id: UUID,
    payload: ModerationActionCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    action = moderation_service.execute_action(
        db=db,
        case_id=case_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=action)


@router.get(
    "/moderation/cases/{case_id}/history",
    response_model=StandardResponse[List[ModerationActionDTO]],
    status_code=status.HTTP_200_OK,
    summary="Retrieve chronological review action history for a specific moderation case",
)
@admin_alias_router.get(
    "/moderation/cases/{case_id}/history",
    response_model=StandardResponse[List[ModerationActionDTO]],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_moderation_case_history(
    case_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    history = moderation_service.get_case_history(db=db, case_id=case_id)
    return success_response(data=history)


@router.get(
    "/moderation/actions",
    response_model=PaginatedResponse[ModerationActionDTO],
    status_code=status.HTTP_200_OK,
    summary="Query immutable moderation actions audit trail across all cases",
)
@admin_alias_router.get(
    "/moderation/actions",
    response_model=PaginatedResponse[ModerationActionDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_moderation_actions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    moderator_user_id: Optional[UUID] = Query(None, description="Filter by moderator ID"),
    action_type: Optional[str] = Query(None, pattern="^(approve|reject|unpublish|warn|escalate)$"),
    from_date: Optional[datetime] = Query(None, description="Start date filter"),
    to_date: Optional[datetime] = Query(None, description="End date filter"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    items, total = moderation_service.list_actions(
        db=db,
        page=page,
        page_size=page_size,
        moderator_user_id=moderator_user_id,
        action_type=action_type,
        from_date=from_date,
        to_date=to_date,
    )
    return paginated_response(items=items, total_items=total, page=page, page_size=page_size)


# =============================================================================
# Milestone M2: Feature 13 Programme Suspension & Takedown Endpoints
# =============================================================================

@router.post(
    "/moderation/programmes/{programme_id}/suspend",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Non-destructively suspend programme publication and delist from catalog",
)
@admin_alias_router.post(
    "/moderation/programmes/{programme_id}/suspend",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def suspend_programme(
    programme_id: UUID,
    payload: ProgrammeSuspensionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    result = moderation_service.suspend_programme(
        db=db,
        programme_id=programme_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


@router.post(
    "/moderation/programmes/{programme_id}/reinstate",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Reinstate suspended programme back to published status",
)
@admin_alias_router.post(
    "/moderation/programmes/{programme_id}/reinstate",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def reinstate_programme(
    programme_id: UUID,
    payload: ProgrammeReinstatementRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    result = moderation_service.reinstate_programme(
        db=db,
        programme_id=programme_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


@router.post(
    "/moderation/programmes/{programme_id}/takedown",
    response_model=StandardResponse[ProgrammeTakedownResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical takedown alias for programme moderation suspension",
)
@admin_alias_router.post(
    "/moderation/programmes/{programme_id}/takedown",
    response_model=StandardResponse[ProgrammeTakedownResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def takedown_programme_alias(
    programme_id: UUID,
    payload: ProgrammeTakedownRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer", "platform_admin")
    ),
):
    result = moderation_service.takedown_programme(
        db=db,
        programme_id=programme_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)


# =============================================================================
# Milestone M2: Feature 14 Professional Practice Suspension & Reinstatement Endpoints
# =============================================================================

@router.post(
    "/professionals/{profile_id}/suspend",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Suspend professional practice authorization while strictly preserving student/client user account",
)
@admin_alias_router.post(
    "/professionals/{profile_id}/suspend",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def suspend_professional_practice(
    profile_id: UUID,
    payload: ProfessionalPracticeSuspensionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "platform_admin")
    ),
):
    profile, auth = moderation_service.suspend_professional_practice(
        db=db,
        profile_id=profile_id,
        admin_user_id=principal.id,
        reason=payload.reason,
        disciplinary_reference=payload.disciplinary_reference,
    )
    user = db.get(User, profile.user_id)
    dto = ProfessionalPracticeStatusResponseDTO(
        profile_id=profile.id,
        user_id=profile.user_id,
        professional_title=profile.professional_title,
        is_published=profile.is_published,
        authorization_status=auth.authorization_status if auth else "suspended",
        user_account_status=user.account_status if user else "active",
        user_access_preserved={"learner_courses_active": True, "personal_therapy_active": True},
        action_timestamp=datetime.now(timezone.utc),
        message="Professional practice suspended. User account remains active for learning and therapy.",
    )
    return success_response(data=dto)


@router.post(
    "/professionals/{profile_id}/reinstate",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Reinstate professional practice authorization and restore public directory visibility",
)
@admin_alias_router.post(
    "/professionals/{profile_id}/reinstate",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def reinstate_professional_practice(
    profile_id: UUID,
    payload: ProfessionalPracticeReinstateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "platform_admin")
    ),
):
    profile, auth = moderation_service.reinstate_professional_practice(
        db=db,
        profile_id=profile_id,
        admin_user_id=principal.id,
        reason=payload.reason,
        clearance_reference=payload.clearance_reference,
    )
    user = db.get(User, profile.user_id)
    message = (
        "Professional practice reinstated successfully. Public directory visibility restored."
        if profile.is_published
        else "Professional practice authorization reinstated; profile remains unpublished until active account, active services, and subscription criteria are met."
    )
    dto = ProfessionalPracticeStatusResponseDTO(
        profile_id=profile.id,
        user_id=profile.user_id,
        professional_title=profile.professional_title,
        is_published=profile.is_published,
        authorization_status=auth.authorization_status if auth else "pending",
        user_account_status=user.account_status if user else "active",
        user_access_preserved={"learner_courses_active": True, "personal_therapy_active": True},
        action_timestamp=datetime.now(timezone.utc),
        message=message,
    )
    return success_response(data=dto)


# =============================================================================
# Milestone M3: Support Ticket Lifecycle & Dynamic SLAs (Features 16–18, 24)
# =============================================================================

@support_router.post(
    "/tickets",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new support inquiry",
)
@router.post(
    "/tickets",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_support_ticket(
    payload: SupportTicketCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    ticket = administration_service.create_ticket(
        db=db,
        payload=payload,
        reporter_id=principal.id,
    )
    return success_response(data=ticket, status_code=status.HTTP_201_CREATED)


@support_router.get(
    "/tickets",
    response_model=PaginatedResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    summary="List support tickets (scoped to reporter for clients; global for staff)",
)
@router.get(
    "/tickets",
    response_model=PaginatedResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.get(
    "/tickets",
    response_model=PaginatedResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_support_tickets(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by ticket status"),
    priority: Optional[str] = Query(None, description="Filter by priority tier"),
    category: Optional[str] = Query(None, description="Filter by inquiry category"),
    assigned_agent_id: Optional[UUID] = Query(None, description="Filter by assigned staff agent ID"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    items, total = administration_service.list_tickets(
        db=db,
        principal=principal,
        page=page,
        page_size=page_size,
        status=status_filter,
        priority=priority,
        category=category,
        assigned_agent_id=assigned_agent_id,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@support_router.get(
    "/tickets/{ticket_id}",
    response_model=StandardResponse[SupportTicketDetailDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve support ticket details with strict internal notes isolation",
)
@router.get(
    "/tickets/{ticket_id}",
    response_model=StandardResponse[SupportTicketDetailDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.get(
    "/tickets/{ticket_id}",
    response_model=StandardResponse[SupportTicketDetailDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_support_ticket_detail(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    ticket = administration_service.get_ticket_detail(
        db=db,
        ticket_id=ticket_id,
        principal=principal,
    )
    return success_response(data=ticket)


@support_router.patch(
    "/tickets/{ticket_id}/status",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    summary="Update support ticket lifecycle status (requires resolution notes if resolving)",
)
@router.patch(
    "/tickets/{ticket_id}/status",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.patch(
    "/tickets/{ticket_id}/status",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def update_support_ticket_status(
    ticket_id: UUID,
    payload: TicketStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("support_agent", "platform_admin", "complaints_officer")
    ),
):
    ticket = administration_service.update_ticket_status(
        db=db,
        ticket_id=ticket_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=ticket)


@support_router.post(
    "/tickets/{ticket_id}/assign",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    summary="Assign support ticket to a staff member (deactivates prior active assignment)",
)
@router.post(
    "/tickets/{ticket_id}/assign",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets/{ticket_id}/assign",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def assign_support_ticket(
    ticket_id: UUID,
    payload: TicketAssignmentRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("support_agent", "platform_admin")
    ),
):
    assignment = administration_service.assign_ticket(
        db=db,
        ticket_id=ticket_id,
        agent_user_id=payload.agent_user_id,
        principal=principal,
    )
    return success_response(data=assignment)


@support_router.post(
    "/tickets/{ticket_id}/claim",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    summary="Self-claim ticket assignment by acting staff agent",
)
@router.post(
    "/tickets/{ticket_id}/claim",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets/{ticket_id}/claim",
    response_model=StandardResponse[TicketAssignmentDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def claim_support_ticket(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("support_agent", "platform_admin")
    ),
):
    assignment = administration_service.claim_ticket(
        db=db,
        ticket_id=ticket_id,
        principal=principal,
    )
    return success_response(data=assignment)


@support_router.post(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[TicketMessageDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Append a message or confidential staff note to ticket thread",
)
@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[TicketMessageDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[TicketMessageDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def append_support_ticket_message(
    ticket_id: UUID,
    payload: TicketMessageCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    msg = administration_service.append_ticket_message(
        db=db,
        ticket_id=ticket_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=msg, status_code=status.HTTP_201_CREATED)


@support_router.get(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[List[TicketMessageDTO]],
    status_code=status.HTTP_200_OK,
    summary="Retrieve threaded message history for a ticket",
)
@router.get(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[List[TicketMessageDTO]],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.get(
    "/tickets/{ticket_id}/messages",
    response_model=StandardResponse[List[TicketMessageDTO]],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_support_ticket_messages(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    ticket_detail = administration_service.get_ticket_detail(
        db=db,
        ticket_id=ticket_id,
        principal=principal,
    )
    return success_response(data=ticket_detail.messages)


@support_router.post(
    "/tickets/{ticket_id}/reopen",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    summary="Reopen a resolved ticket within allowed window",
)
@router.post(
    "/tickets/{ticket_id}/reopen",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets/{ticket_id}/reopen",
    response_model=StandardResponse[SupportTicketDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def reopen_support_ticket(
    ticket_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    ticket = administration_service.reopen_ticket(
        db=db,
        ticket_id=ticket_id,
        principal=principal,
    )
    return success_response(data=ticket)


@support_router.post(
    "/tickets/{ticket_id}/escalate-to-safeguarding",
    response_model=StandardResponse[TicketBlindEscalationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Execute blind escalation of ticket to Safeguarding Unit (Feature 24)",
)
@support_router.post(
    "/tickets/{ticket_id}/escalate-safeguarding",
    response_model=StandardResponse[TicketBlindEscalationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@router.post(
    "/tickets/{ticket_id}/escalate-to-safeguarding",
    response_model=StandardResponse[TicketBlindEscalationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
@admin_alias_router.post(
    "/tickets/{ticket_id}/escalate-to-safeguarding",
    response_model=StandardResponse[TicketBlindEscalationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def escalate_ticket_to_safeguarding(
    ticket_id: UUID,
    payload: TicketBlindEscalationRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("support_agent", "platform_admin", "complaints_officer")
    ),
):
    res = safeguarding_service.escalate_support_ticket_blind(
        db=db,
        principal=principal,
        ticket_id=ticket_id,
        risk_level=payload.risk_level,
        incident_category=payload.incident_category,
        escalation_notes=payload.escalation_notes,
    )
    return success_response(data=res)


# =============================================================================
# Milestone M3: Formal Complaints & Disciplinary Sanctions (Features 19–20)
# =============================================================================

@router.post(
    "/complaints",
    response_model=StandardResponse[ComplaintDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Submit a formal grievance against a platform participant (Feature 19)",
)
@admin_alias_router.post(
    "/complaints",
    response_model=StandardResponse[ComplaintDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_complaint(
    payload: ComplaintCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    complaint = administration_service.create_complaint(
        db=db,
        payload=payload,
        principal=principal,
    )
    return success_response(data=complaint, status_code=status.HTTP_201_CREATED)


@router.get(
    "/complaints",
    response_model=PaginatedResponse[ComplaintDTO],
    status_code=status.HTTP_200_OK,
    summary="List complaints with role-based scoping (staff view all; users view their own)",
)
@admin_alias_router.get(
    "/complaints",
    response_model=PaginatedResponse[ComplaintDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_complaints(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by complaint status"),
    category: Optional[str] = Query(None, alias="complaint_category", description="Filter by complaint category"),
    respondent_user_id: Optional[UUID] = Query(None, description="Filter by respondent user ID"),
    complainant_user_id: Optional[UUID] = Query(None, description="Filter by complainant user ID"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    items, total = administration_service.list_complaints(
        db=db,
        principal=principal,
        page=page,
        page_size=page_size,
        status=status_filter,
        complaint_category=category,
        respondent_user_id=respondent_user_id,
        complainant_user_id=complainant_user_id,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/complaints/{complaint_id}",
    response_model=StandardResponse[ComplaintDetailDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve complaint detail including full review and sanction history",
)
@admin_alias_router.get(
    "/complaints/{complaint_id}",
    response_model=StandardResponse[ComplaintDetailDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_complaint_detail(
    complaint_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    complaint = administration_service.get_complaint_detail(
        db=db,
        complaint_id=complaint_id,
        principal=principal,
    )
    return success_response(data=complaint)


@router.patch(
    "/complaints/{complaint_id}/status",
    response_model=StandardResponse[ComplaintDTO],
    status_code=status.HTTP_200_OK,
    summary="Update complaint lifecycle status with check constraint reconciliation",
)
@admin_alias_router.patch(
    "/complaints/{complaint_id}/status",
    response_model=StandardResponse[ComplaintDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def update_complaint_status(
    complaint_id: UUID,
    payload: ComplaintStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("complaints_officer", "compliance_officer", "platform_admin")
    ),
):
    complaint = administration_service.update_complaint_status(
        db=db,
        complaint_id=complaint_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=complaint)


@router.post(
    "/complaints/{complaint_id}/reviews",
    response_model=StandardResponse[ComplaintReviewDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Record investigative review findings or disciplinary sanction on complaint",
)
@admin_alias_router.post(
    "/complaints/{complaint_id}/reviews",
    response_model=StandardResponse[ComplaintReviewDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def record_complaint_review(
    complaint_id: UUID,
    payload: ComplaintReviewCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("complaints_officer", "compliance_officer")
    ),
):
    review = administration_service.record_complaint_review(
        db=db,
        complaint_id=complaint_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=review, status_code=status.HTTP_201_CREATED)


@router.post(
    "/complaints/{complaint_id}/remedies/refund",
    response_model=StandardResponse[RefundRecommendedSignal],
    status_code=status.HTTP_200_OK,
    summary="Emit financial restitution refund recommendation to Group E (APP-02 compliance)",
)
@admin_alias_router.post(
    "/complaints/{complaint_id}/remedies/refund",
    response_model=StandardResponse[RefundRecommendedSignal],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def emit_complaint_refund_recommendation(
    complaint_id: UUID,
    payload: ComplaintRefundRecommendationRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("complaints_officer", "compliance_officer")
    ),
):
    signal = administration_service.emit_complaint_refund_recommendation(
        db=db,
        complaint_id=complaint_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=signal)


@router.post(
    "/complaints/{complaint_id}/sanctions/suspend-practice",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Suspend practitioner practice decoupled from user account (APP-01 compliance)",
)
@admin_alias_router.post(
    "/complaints/{complaint_id}/sanctions/suspend-practice",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def refer_complaint_practice_suspension(
    complaint_id: UUID,
    payload: ComplaintPracticeSuspensionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("complaints_officer", "compliance_officer")
    ),
):
    dto = administration_service.refer_complaint_practice_suspension(
        db=db,
        complaint_id=complaint_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=dto)


# =============================================================================
# Milestone M5: Privacy Notices & Consent Endpoints (Feature 36)
# =============================================================================

@router.get(
    "/privacy-notices",
    response_model=StandardResponse[List[PrivacyNoticeVersionDTO]],
    status_code=status.HTTP_200_OK,
    summary="List all statutory privacy notice versions",
)
@admin_alias_router.get(
    "/privacy-notices",
    response_model=StandardResponse[List[PrivacyNoticeVersionDTO]],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_privacy_notices(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    notices = privacy_service.list_privacy_notices(db=db)
    return success_response(data=notices)


@router.get(
    "/privacy-notices/active",
    response_model=StandardResponse[PrivacyNoticeVersionDTO],
    status_code=status.HTTP_200_OK,
    summary="Get currently active statutory privacy notice",
)
@admin_alias_router.get(
    "/privacy-notices/active",
    response_model=StandardResponse[PrivacyNoticeVersionDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_active_privacy_notice(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    notice = privacy_service.get_active_privacy_notice(db=db)
    return success_response(data=notice)


@router.post(
    "/privacy-notices",
    response_model=StandardResponse[PrivacyNoticeVersionDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Publish new statutory privacy notice version",
)
@admin_alias_router.post(
    "/privacy-notices",
    response_model=StandardResponse[PrivacyNoticeVersionDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_privacy_notice(
    payload: PrivacyNoticeCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "platform_admin")
    ),
):
    notice = privacy_service.create_privacy_notice(
        db=db,
        principal=principal,
        request=payload,
    )
    return success_response(data=notice, status_code=status.HTTP_201_CREATED)


@router.post(
    "/privacy-notices/{notice_id}/acknowledge",
    response_model=StandardResponse[PrivacyAcknowledgementDTO],
    status_code=status.HTTP_200_OK,
    summary="Record user acknowledgement of privacy policy version",
)
@admin_alias_router.post(
    "/privacy-notices/{notice_id}/acknowledge",
    response_model=StandardResponse[PrivacyAcknowledgementDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def acknowledge_privacy_notice(
    notice_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    ack = privacy_service.record_acknowledgement(
        db=db,
        principal=principal,
        notice_version_id=notice_id,
    )
    return success_response(data=ack)


# =============================================================================
# Milestone M5: Data Retention Holds (Features 39 & 40)
# =============================================================================

@router.post(
    "/retention-holds",
    response_model=StandardResponse[DataRetentionHoldDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Place legal, safeguarding, or regulatory retention hold",
)
@admin_alias_router.post(
    "/retention-holds",
    response_model=StandardResponse[DataRetentionHoldDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_retention_hold(
    payload: DataRetentionHoldCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "safeguarding_lead", "platform_admin")
    ),
):
    hold = privacy_service.create_retention_hold(
        db=db,
        principal=principal,
        request=payload,
    )
    return success_response(data=hold, status_code=status.HTTP_201_CREATED)


@router.get(
    "/retention-holds",
    response_model=StandardResponse[List[DataRetentionHoldDTO]],
    status_code=status.HTTP_200_OK,
    summary="List retention holds with optional filters",
)
@admin_alias_router.get(
    "/retention-holds",
    response_model=StandardResponse[List[DataRetentionHoldDTO]],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_retention_holds(
    target_entity_id: Optional[UUID] = Query(None, description="Filter by entity ID"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "safeguarding_lead", "platform_admin", "operations_director")
    ),
):
    holds = privacy_service.list_retention_holds(
        db=db,
        principal=principal,
        target_entity_id=target_entity_id,
        is_active=is_active,
    )
    return success_response(data=holds)


@router.patch(
    "/retention-holds/{hold_id}/release",
    response_model=StandardResponse[DataRetentionHoldDTO],
    status_code=status.HTTP_200_OK,
    summary="Release retention hold backed by mandatory justification",
)
@admin_alias_router.patch(
    "/retention-holds/{hold_id}/release",
    response_model=StandardResponse[DataRetentionHoldDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def release_retention_hold(
    hold_id: UUID,
    payload: DataRetentionHoldReleaseRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "safeguarding_lead", "platform_admin")
    ),
):
    hold = privacy_service.release_retention_hold(
        db=db,
        principal=principal,
        hold_id=hold_id,
        request=payload,
    )
    return success_response(data=hold)


# =============================================================================
# Milestone M5: Data Subject Requests (DSR) (Features 37, 38 & 40)
# =============================================================================

@router.post(
    "/dsr",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Lodge a statutory Data Subject Request (30-day countdown)",
)
@admin_alias_router.post(
    "/dsr",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_dsr(
    payload: DataSubjectRequestCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    dsr = privacy_service.create_dsr(
        db=db,
        principal=principal,
        request=payload,
    )
    return success_response(data=dsr, status_code=status.HTTP_201_CREATED)


@router.get(
    "/dsr",
    response_model=PaginatedResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    summary="List Data Subject Requests",
)
@admin_alias_router.get(
    "/dsr",
    response_model=PaginatedResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_dsrs(
    user_id: Optional[UUID] = Query(None, description="Filter by user ID (staff only)"),
    request_type: Optional[str] = Query(None, description="Filter by request type"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    items, total = privacy_service.list_dsrs(
        db=db,
        principal=principal,
        user_id=user_id,
        request_type=request_type,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/dsr/{request_id}",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    summary="Get Data Subject Request detail with event timeline",
)
@admin_alias_router.get(
    "/dsr/{request_id}",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def get_dsr(
    request_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    dsr = privacy_service.get_dsr(
        db=db,
        principal=principal,
        request_id=request_id,
    )
    return success_response(data=dsr)


@router.patch(
    "/dsr/{request_id}/status",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    summary="Update DSR status and append timeline note",
)
@admin_alias_router.patch(
    "/dsr/{request_id}/status",
    response_model=StandardResponse[DataSubjectRequestDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def update_dsr_status(
    request_id: UUID,
    payload: DataSubjectRequestStatusUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "platform_admin")
    ),
):
    dsr = privacy_service.update_dsr_status(
        db=db,
        principal=principal,
        request_id=request_id,
        update_req=payload,
    )
    return success_response(data=dsr)


@router.post(
    "/dsr/{request_id}/execute-erasure",
    response_model=StandardResponse[AccountErasureExecutionResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Execute lawful account erasure and pseudonymization (Features 38 & 40)",
)
@admin_alias_router.post(
    "/dsr/{request_id}/execute-erasure",
    response_model=StandardResponse[AccountErasureExecutionResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def execute_dsr_erasure(
    request_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("compliance_officer", "platform_admin")
    ),
):
    result = privacy_service.execute_account_erasure(
        db=db,
        principal=principal,
        request_id=request_id,
    )
    return success_response(data=result)


# =============================================================================
# Milestone M5: Audit Log & Cryptographic Verification Endpoints (Features 32 & 33)
# =============================================================================

@router.get(
    "/audit-events",
    response_model=PaginatedResponse[AuditEventDTO],
    status_code=status.HTTP_200_OK,
    summary="List audit events with correlation and filtering",
)
@admin_alias_router.get(
    "/audit-events",
    response_model=PaginatedResponse[AuditEventDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def list_audit_events(
    event_type: Optional[str] = Query(None),
    actor_user_id: Optional[UUID] = Query(None),
    resource_type: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("platform_admin", "compliance_officer", "operations_director")
    ),
):
    items, total = privacy_service.list_audit_events(
        db=db,
        principal=principal,
        event_type=event_type,
        actor_user_id=actor_user_id,
        resource_type=resource_type,
        outcome=outcome,
        page=page,
        page_size=page_size,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/audit-events/verify-chain",
    response_model=StandardResponse[AuditChainVerificationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Verify cryptographic SHA-256 forward hash chain integrity across audit events",
)
@admin_alias_router.post(
    "/audit-events/verify-chain",
    response_model=StandardResponse[AuditChainVerificationResponseDTO],
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
def verify_audit_hash_chain(
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("platform_admin", "compliance_officer", "operations_director")
    ),
):
    res = privacy_service.verify_audit_chain(db=db, limit=limit)
    return success_response(data=res)


__all__ = [
    "router",
    "admin_alias_router",
    "support_router",
    "safeguarding_router",
]

