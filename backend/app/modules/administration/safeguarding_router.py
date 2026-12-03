"""Air-Gapped Safeguarding Route Handlers (Milestone M3, Features 21–25).

Enforces strict boundary isolation:
- platform_admin and general support staff receive HTTP 403 Forbidden
- Global platform oversight for safeguarding_lead
- Row-Level Security (case-assigned only) for safeguarding_officer
- Presigned evidence generation with HMAC token stripping before audit logging
- Chronological immutable event timeline and statutory reporting
"""
from __future__ import annotations

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.api.dependencies.storage import get_storage_provider
from backend.app.api.responses import paginated_response, success_response
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.response import PaginatedResponse, StandardResponse
from backend.app.core.contracts.storage import StorageProviderProtocol
from backend.app.core.exceptions import AuthorizationError
from backend.app.modules.administration.safeguarding_service import safeguarding_service
from backend.app.modules.administration.schemas import (
    CrisisInterventionRequest,
    SafeguardingAssignmentDTO,
    SafeguardingAssignmentRequest,
    SafeguardingCaseCreateRequest,
    SafeguardingCaseDTO,
    SafeguardingCaseUpdateRequest,
    SafeguardingEventCreateRequest,
    SafeguardingEventDTO,
    SafeguardingEvidenceCreateRequest,
    SafeguardingEvidenceDTO,
    StatutoryEscalationRequest,
)

# Dedicated air-gapped safeguarding router
safeguarding_router = APIRouter(prefix="/safeguarding", tags=["Safeguarding Operations & Evidence"])


def require_safeguarding_access(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
) -> AuthenticatedPrincipal:
    """Air-gapped guard for Safeguarding Operations.

    Accessible EXCLUSIVELY to safeguarding_lead and safeguarding_officer.
    Strictly forbids platform_admin, super_admin, and support_agent from bypassing.
    """
    if not (
        principal.has_role("safeguarding_lead")
        or principal.has_role("safeguarding_officer")
    ):
        raise AuthorizationError(
            code="FORBIDDEN",
            message="Access denied: Safeguarding Unit authorization required. Air-gapped boundary enforced.",
        )
    return principal


def require_safeguarding_lead(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
) -> AuthenticatedPrincipal:
    """Air-gapped guard for Safeguarding Lead administrative actions.

    Strictly forbids platform_admin, support_agent, and unassigned officers from bypassing.
    """
    if not principal.has_role("safeguarding_lead"):
        raise AuthorizationError(
            code="FORBIDDEN",
            message="Access denied: Safeguarding Lead role required. Air-gapped boundary enforced.",
        )
    return principal


# =============================================================================
# Feature 21 & 22: Isolated Safeguarding Case Boundary & RLS
# =============================================================================

@safeguarding_router.get(
    "/cases",
    response_model=PaginatedResponse[SafeguardingCaseDTO],
    status_code=status.HTTP_200_OK,
    summary="List safeguarding cases enforcing Row-Level Security",
)
def list_safeguarding_cases(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by case status"),
    risk_level: Optional[str] = Query(None, description="Filter by risk level"),
    affected_user_id: Optional[UUID] = Query(None, description="Filter by affected user ID"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    items, total = safeguarding_service.list_cases(
        db=db,
        principal=principal,
        status=status_filter,
        risk_level=risk_level,
        affected_user_id=affected_user_id,
        page=page,
        page_size=page_size,
    )
    return paginated_response(
        items=items,
        total_items=total,
        page=page,
        page_size=page_size,
    )


@safeguarding_router.post(
    "/cases",
    response_model=StandardResponse[SafeguardingCaseDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Open a confidential safeguarding case",
)
def create_safeguarding_case(
    payload: SafeguardingCaseCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    case = safeguarding_service.create_case(
        db=db,
        principal=principal,
        request=payload,
    )
    return success_response(data=case, status_code=status.HTTP_201_CREATED)


@safeguarding_router.get(
    "/cases/{case_id}",
    response_model=StandardResponse[SafeguardingCaseDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve confidential safeguarding case detail with sensitive access audit",
)
def get_safeguarding_case(
    case_id: UUID,
    request: Request,
    access_reason: Optional[str] = Query(None, description="Mandatory audit justification (>= 10 chars) for sensitive inspection"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    case = safeguarding_service.get_case(
        db=db,
        principal=principal,
        case_id=case_id,
        access_reason=access_reason,
        ip_address=ip_addr,
    )
    return success_response(data=case)


@safeguarding_router.patch(
    "/cases/{case_id}",
    response_model=StandardResponse[SafeguardingCaseDTO],
    status_code=status.HTTP_200_OK,
    summary="Update safeguarding case status, risk level, or resolution notes",
)
def update_safeguarding_case(
    case_id: UUID,
    payload: SafeguardingCaseUpdateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    case = safeguarding_service.update_case(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
    )
    return success_response(data=case)


@safeguarding_router.post(
    "/cases/{case_id}/assignments",
    response_model=StandardResponse[SafeguardingAssignmentDTO],
    status_code=status.HTTP_200_OK,
    summary="Assign an officer to a safeguarding case (Safeguarding Lead only)",
)
def assign_officer_to_case(
    case_id: UUID,
    payload: SafeguardingAssignmentRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_lead),
):
    assignment = safeguarding_service.assign_officer(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
    )
    return success_response(data=assignment)


# =============================================================================
# Feature 23: Private Evidence Metadata & Presigned Storage
# =============================================================================

@safeguarding_router.post(
    "/cases/{case_id}/evidence",
    response_model=StandardResponse[SafeguardingEvidenceDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Register private evidence metadata and obtain presigned upload URL",
)
async def create_evidence_upload(
    case_id: UUID,
    payload: SafeguardingEvidenceCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    evidence = await safeguarding_service.create_evidence_upload(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
        storage=storage,
        ip_address=ip_addr,
    )
    return success_response(data=evidence, status_code=status.HTTP_201_CREATED)


@safeguarding_router.get(
    "/cases/{case_id}/evidence/{evidence_id}/download",
    response_model=StandardResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Generate short-lived presigned download URL with token-stripped audit log",
)
async def download_case_evidence(
    case_id: UUID,
    evidence_id: UUID,
    request: Request,
    access_reason: str = Query(..., min_length=10, description="Mandatory statutory audit justification (>= 10 chars)"),
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
    storage: StorageProviderProtocol = Depends(get_storage_provider),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    download_url = await safeguarding_service.create_evidence_download(
        db=db,
        principal=principal,
        case_id=case_id,
        evidence_id=evidence_id,
        access_reason=access_reason,
        storage=storage,
        ip_address=ip_addr,
    )
    return success_response(data={"download_url": download_url, "expires_in_seconds": 900})


# =============================================================================
# Feature 25: Chronological Event Timeline & Statutory Reporting
# =============================================================================

@safeguarding_router.get(
    "/cases/{case_id}/events",
    response_model=StandardResponse[List[SafeguardingEventDTO]],
    status_code=status.HTTP_200_OK,
    summary="Retrieve chronological timeline events ordered strictly by occurred_at ASC",
)
def list_case_events(
    case_id: UUID,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    events = safeguarding_service.list_events(
        db=db,
        principal=principal,
        case_id=case_id,
    )
    return success_response(data=events)


@safeguarding_router.post(
    "/cases/{case_id}/events",
    response_model=StandardResponse[SafeguardingEventDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Append an immutable chronological timeline event",
)
def append_case_event(
    case_id: UUID,
    payload: SafeguardingEventCreateRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    event = safeguarding_service.append_event(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
    )
    return success_response(data=event, status_code=status.HTTP_201_CREATED)


@safeguarding_router.post(
    "/cases/{case_id}/crisis-intervention",
    response_model=StandardResponse[SafeguardingEventDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Record immediate crisis intervention action in the timeline",
)
def record_crisis_intervention(
    case_id: UUID,
    payload: CrisisInterventionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_access),
):
    event = safeguarding_service.record_crisis_intervention(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
    )
    return success_response(data=event, status_code=status.HTTP_201_CREATED)


@safeguarding_router.post(
    "/cases/{case_id}/statutory-escalation",
    response_model=StandardResponse[SafeguardingEventDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Record statutory escalation to Childline 116 or Police (Safeguarding Lead only)",
)
def record_statutory_escalation(
    case_id: UUID,
    payload: StatutoryEscalationRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(require_safeguarding_lead),
):
    event = safeguarding_service.record_statutory_escalation(
        db=db,
        principal=principal,
        case_id=case_id,
        request=payload,
    )
    return success_response(data=event, status_code=status.HTTP_201_CREATED)


__all__ = [
    "safeguarding_router",
    "require_safeguarding_access",
    "require_safeguarding_lead",
]
