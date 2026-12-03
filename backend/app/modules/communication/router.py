"""Communication & Notifications Domain Router (Milestone M4, Features 26–31).

Provides:
- In-App User Notifications (inbox, unread counts, mark-read, preferences)
- Notification Templates Management (list, create, update, preview)
- Hardened Jinja2 Sandboxing & Strict Data Minimization Validation
"""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import (
    action_response,
    paginated_response,
    success_response,
)
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.response import (
    ActionResponse,
    PaginatedResponse,
    StandardResponse,
)
from backend.app.core.exceptions import AuthorizationError
from backend.app.modules.communication.schemas import (
    NotificationDTO,
    NotificationPreferenceUpdate,
    NotificationTemplateCreateRequest,
    NotificationTemplateDTO,
    NotificationTemplateUpdateRequest,
    TemplateRenderPreviewRequest,
    TemplateRenderPreviewResponse,
    UnreadNotificationCountDTO,
)
from backend.app.modules.communication.service import communication_service

router = APIRouter(prefix="/communication", tags=["Notifications & User Communications"])


def require_comm_staff(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
) -> AuthenticatedPrincipal:
    """Verifies caller is an administrator or communications specialist."""
    if not (
        principal.has_role("platform_admin")
        or principal.has_role("communications_specialist")
        or principal.has_role("operations_director")
    ):
        raise AuthorizationError(
            code="FORBIDDEN",
            message="Access denied: Administrative privileges required to manage templates.",
        )
    return principal


# =============================================================================
# User In-App Notifications & Preferences
# =============================================================================

@router.get(
    "/notifications",
    response_model=PaginatedResponse[NotificationDTO],
    status_code=status.HTTP_200_OK,
    summary="List in-app notifications for authenticated user",
)
def list_user_notifications(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    is_read: Optional[bool] = Query(None, description="Filter by read status"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    items, total = communication_service.list_user_notifications(
        db=db,
        principal=principal,
        is_read=is_read,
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
    "/notifications/unread-count",
    response_model=StandardResponse[UnreadNotificationCountDTO],
    status_code=status.HTTP_200_OK,
    summary="Get unread notification count badge",
)
def get_unread_count(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    counts = communication_service.count_unread(db=db, principal=principal)
    return success_response(data=counts)


@router.patch(
    "/notifications/{notification_id}/read",
    response_model=StandardResponse[NotificationDTO],
    status_code=status.HTTP_200_OK,
    summary="Mark individual notification as read",
)
def mark_notification_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    notif = communication_service.mark_notification_read(
        db=db,
        principal=principal,
        notification_id=notification_id,
    )
    return success_response(data=notif)


@router.post(
    "/notifications/mark-all-read",
    response_model=ActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark all unread notifications as read",
)
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    updated_count = communication_service.mark_all_read(db=db, principal=principal)
    return action_response(message=f"Marked {updated_count} notifications as read.")


@router.get(
    "/preferences",
    response_model=StandardResponse[List[dict]],
    status_code=status.HTTP_200_OK,
    summary="List persisted notification channel preferences for authenticated user",
)
def get_preferences(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    prefs = communication_service.get_notification_preferences(db=db, principal=principal)
    return success_response(data=prefs)


@router.put(
    "/preferences",
    response_model=StandardResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Update channel preferences (Statutory security opt-out prohibited)",
)
def update_preferences(
    payload: NotificationPreferenceUpdate,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
):
    result = communication_service.update_notification_preferences(
        db=db,
        principal=principal,
        update_req=payload,
    )
    return success_response(data=result)


# =============================================================================
# Notification Templates & Sandboxed Preview
# =============================================================================

@router.get(
    "/templates",
    response_model=StandardResponse[List[NotificationTemplateDTO]],
    status_code=status.HTTP_200_OK,
    summary="List notification templates across 21-event catalogue",
)
def list_templates(
    category: Optional[str] = Query(None, description="Filter by category"),
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    templates = communication_service.list_templates(
        db=db,
        category=category,
        is_active=is_active,
    )
    return success_response(data=templates)


@router.get(
    "/templates/{template_id}",
    response_model=StandardResponse[NotificationTemplateDTO],
    status_code=status.HTTP_200_OK,
    summary="Get notification template details",
)
def get_template(
    template_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    template = communication_service.get_template(db=db, template_id=template_id)
    return success_response(data=template)


@router.post(
    "/templates",
    response_model=StandardResponse[NotificationTemplateDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new notification template",
)
def create_template(
    payload: NotificationTemplateCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    template = communication_service.create_template(
        db=db,
        principal=principal,
        request=payload,
    )
    return success_response(data=template, status_code=status.HTTP_201_CREATED)


@router.patch(
    "/templates/{template_id}",
    response_model=StandardResponse[NotificationTemplateDTO],
    status_code=status.HTTP_200_OK,
    summary="Update template content with automatic version snapshot",
)
def update_template(
    template_id: UUID,
    payload: NotificationTemplateUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    template = communication_service.update_template(
        db=db,
        principal=principal,
        template_id=template_id,
        request=payload,
    )
    return success_response(data=template)


@router.post(
    "/templates/render-preview",
    response_model=StandardResponse[TemplateRenderPreviewResponse],
    status_code=status.HTTP_200_OK,
    summary="Preview sandboxed template rendering with data minimization check",
)
def render_template_preview(
    payload: TemplateRenderPreviewRequest,
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    preview = communication_service.preview_template(request=payload)
    return success_response(data=preview)


@router.post(
    "/templates/seed-catalogue",
    response_model=ActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Seed the complete 21-event production notification catalogue",
)
def seed_catalogue(
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_comm_staff),
):
    count = communication_service.seed_production_catalogue(db=db)
    return action_response(message=f"Seeded {count} notification templates from 21-event catalogue.")


__all__ = ["router", "require_comm_staff"]
