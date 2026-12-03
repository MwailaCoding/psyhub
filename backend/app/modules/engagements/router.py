"""Engagements, Intake & Consent API Routers."""
from __future__ import annotations

from typing import Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.orm import Session

from backend.app.api.dependencies.auth import require_active_principal
from backend.app.api.dependencies.database import get_db
from backend.app.api.responses import paginated_response, success_response
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.contracts.v1.api import PaginatedResponse, StandardResponse
from backend.app.modules.engagements.schemas import (
    AdminSummaryCreateDTO,
    AdminSummaryDTO,
    AutosaveResultDTO,
    ConsentRecordCreateDTO,
    ConsentRecordDTO,
    ConsentTypeWithVersionDTO,
    ConsentVerificationDTO,
    ConsentWithdrawalRequest,
    FollowUpActivityCreateDTO,
    FollowUpActivityDTO,
    FollowUpActivityUpdateDTO,
    IntakeAnswersUpdateDTO,
    IntakeFormDetailDTO,
    IntakeFormSummaryDTO,
    IntakeReviewRequest,
    IntakeSubmissionCreateDTO,
    IntakeSubmissionDetailDTO,
    IntakeSubmissionDTO,
    ObjectiveCreateDTO,
    ObjectiveDTO,
    ObjectiveUpdateDTO,
    RelationshipCloseRequest,
    RelationshipCreateDTO,
    RelationshipDetailDTO,
    RelationshipPauseRequest,
    RelationshipReopenRequest,
    RelationshipStatusUpdateDTO,
    RelationshipSummaryDTO,
    ResourceAllocationCreateDTO,
    ResourceAllocationDTO,
)
from backend.app.modules.engagements.service import (
    ConsentService,
    EngagementService,
    IntakeService,
)

# =============================================================================
# ROUTERS
# =============================================================================

engagements_router = APIRouter(prefix="/engagements", tags=["Engagements & Clinical Relationships"])
intake_router = APIRouter(prefix="/intake", tags=["Dynamic Clinical Intake"])
consents_router = APIRouter(prefix="/consents", tags=["Versioned Informed Consent"])
sessions_router = APIRouter(prefix="/sessions", tags=["Administrative Session Summaries"])


# =============================================================================
# WS07.1: RELATIONSHIPS & 5-STATE MACHINE
# =============================================================================

@engagements_router.get(
    "/relationships",
    response_model=PaginatedResponse[RelationshipSummaryDTO],
    summary="List therapeutic relationships for the authenticated principal",
)
def list_relationships(
    status: Optional[str] = Query(None, description="Filter by relationship status"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    items, total = service.list_relationships(
        principal=principal,
        status_filter=status,
        page=page,
        limit=limit,
    )
    return paginated_response(items=items, total_items=total, page=page, page_size=limit)


@engagements_router.post(
    "/relationships",
    response_model=StandardResponse[RelationshipDetailDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Initiate a new therapeutic relationship request (Controlled by APP-01)",
)
def initiate_relationship(
    payload: RelationshipCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.initiate_relationship(
        principal=principal,
        professional_profile_id=payload.professional_profile_id,
        client_intake_notes=payload.client_intake_notes,
        preferred_modality=payload.preferred_modality,
    )
    return success_response(data=rel, status_code=status.HTTP_201_CREATED)


@engagements_router.get(
    "/relationships/{id}",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Retrieve detailed relationship record and metadata",
)
def get_relationship_detail(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.get_relationship(relationship_id=id, principal=principal)
    return success_response(data=rel)


@engagements_router.patch(
    "/relationships/{id}",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Update relationship status or metadata",
)
def update_relationship_metadata(
    id: UUID,
    payload: RelationshipStatusUpdateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.get_relationship(relationship_id=id, principal=principal)
    return success_response(data=rel)


@engagements_router.post(
    "/relationships/{id}/accept",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Professional accepts pending or reopened relationship",
)
def accept_relationship(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.accept_relationship(relationship_id=id, principal=principal)
    return success_response(data=rel)


@engagements_router.post(
    "/relationships/{id}/pause",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Temporarily pause an active therapeutic relationship",
)
def pause_relationship(
    id: UUID,
    payload: RelationshipPauseRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.pause_relationship(
        relationship_id=id,
        principal=principal,
        pause_reason=payload.pause_reason,
    )
    return success_response(data=rel)


@engagements_router.post(
    "/relationships/{id}/close",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Formally terminate / close a therapeutic relationship",
)
def close_relationship(
    id: UUID,
    payload: Optional[RelationshipCloseRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    reason = None
    if payload:
        reason = payload.closure_reason or payload.discharge_reason
    rel = service.close_relationship(
        relationship_id=id,
        principal=principal,
        reason=reason,
    )
    return success_response(data=rel)


@engagements_router.post(
    "/relationships/{id}/reopen",
    response_model=StandardResponse[RelationshipDetailDTO],
    summary="Reopen a previously closed therapeutic relationship",
)
def reopen_relationship(
    id: UUID,
    payload: RelationshipReopenRequest,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    rel = service.reopen_relationship(
        relationship_id=id,
        principal=principal,
        reopen_reason=payload.reopen_reason,
    )
    return success_response(data=rel)


# =============================================================================
# WS07.2: COLLABORATIVE OBJECTIVES
# =============================================================================

@engagements_router.get(
    "/relationships/{id}/objectives",
    response_model=StandardResponse[List[ObjectiveDTO]],
    summary="List collaborative treatment objectives for a relationship",
)
def list_objectives(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    objs = service.list_objectives(relationship_id=id, principal=principal)
    return success_response(data=objs)


@engagements_router.post(
    "/relationships/{id}/objectives",
    response_model=StandardResponse[ObjectiveDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Author a new collaborative treatment objective",
)
def create_objective(
    id: UUID,
    payload: ObjectiveCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    obj = service.create_objective(relationship_id=id, principal=principal, dto=payload)
    return success_response(data=obj, status_code=status.HTTP_201_CREATED)


@engagements_router.patch(
    "/objectives/{id}",
    response_model=StandardResponse[ObjectiveDTO],
    summary="Update milestone completion or overall objective status",
)
def update_objective_progress(
    id: UUID,
    payload: ObjectiveUpdateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    obj = service.update_objective(objective_id=id, principal=principal, dto=payload)
    return success_response(data=obj)


# =============================================================================
# WS07.3: ADMINISTRATIVE SESSION SUMMARIES (STRICTLY NON-EHR)
# =============================================================================

@engagements_router.get(
    "/relationships/{id}/summaries",
    response_model=StandardResponse[List[AdminSummaryDTO]],
    summary="List administrative session summaries for a relationship",
)
def list_administrative_summaries(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    summaries = service.list_admin_summaries(relationship_id=id, principal=principal)
    return success_response(data=summaries)


@engagements_router.post(
    "/relationships/{id}/summaries",
    response_model=StandardResponse[AdminSummaryDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create an administrative session summary (Strictly non-EHR)",
)
def create_administrative_summary(
    id: UUID,
    payload: AdminSummaryCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    summary = service.create_admin_summary(relationship_id=id, principal=principal, dto=payload)
    return success_response(data=summary, status_code=status.HTTP_201_CREATED)


@sessions_router.get(
    "/{id}/summary",
    response_model=StandardResponse[AdminSummaryDTO],
    summary="Retrieve administrative summary by session UUID",
)
def get_session_summary_by_session_id(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    summary = service.get_summary_by_session_id(session_id=id, principal=principal)
    return success_response(data=summary)


# =============================================================================
# WS07.4: FOLLOW-UP ACTIVITIES & RESOURCES
# =============================================================================

@engagements_router.get(
    "/relationships/{id}/activities",
    response_model=StandardResponse[List[FollowUpActivityDTO]],
    summary="List assigned homework activities",
)
def list_follow_up_activities(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    acts = service.list_activities(relationship_id=id, principal=principal)
    return success_response(data=acts)


@engagements_router.post(
    "/relationships/{id}/activities",
    response_model=StandardResponse[FollowUpActivityDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Assign follow-up homework activity to client",
)
def assign_follow_up_activity(
    id: UUID,
    payload: FollowUpActivityCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    act = service.create_activity(relationship_id=id, principal=principal, dto=payload)
    return success_response(data=act, status_code=status.HTTP_201_CREATED)


@engagements_router.patch(
    "/activities/{id}",
    response_model=StandardResponse[FollowUpActivityDTO],
    summary="Client marks activity as complete and submits personal reflections",
)
def complete_follow_up_activity(
    id: UUID,
    payload: FollowUpActivityUpdateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    act = service.complete_activity(activity_id=id, principal=principal, dto=payload)
    return success_response(data=act)


@engagements_router.get(
    "/relationships/{id}/resources",
    response_model=StandardResponse[List[ResourceAllocationDTO]],
    summary="List psychoeducational materials shared within the relationship",
)
def list_shared_resources(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    res = service.list_shared_resources(relationship_id=id, principal=principal)
    return success_response(data=res)


@engagements_router.post(
    "/relationships/{id}/resources",
    response_model=StandardResponse[ResourceAllocationDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Share a psychoeducational resource with client",
)
def share_resource(
    id: UUID,
    payload: ResourceAllocationCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = EngagementService(db)
    res = service.share_resource(relationship_id=id, principal=principal, dto=payload)
    return success_response(data=res, status_code=status.HTTP_201_CREATED)


# =============================================================================
# WS07.5: DYNAMIC CLINICAL INTAKE QUESTIONNAIRES
# =============================================================================

@intake_router.get(
    "/forms",
    response_model=StandardResponse[List[IntakeFormSummaryDTO]],
    summary="List active clinical intake form templates",
)
def list_intake_forms(
    professional_profile_id: Optional[UUID] = Query(None, description="Optional filter by practitioner"),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    forms = service.list_forms(professional_profile_id=professional_profile_id)
    return success_response(data=forms)


@intake_router.get(
    "/forms/{id}",
    response_model=StandardResponse[IntakeFormDetailDTO],
    summary="Retrieve dynamic intake form questionnaire schema and constituent items",
)
def get_intake_form_schema(
    id: UUID,
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    form = service.get_form_schema(form_id=id)
    return success_response(data=form)


@intake_router.post(
    "/submissions",
    response_model=StandardResponse[IntakeSubmissionDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Initialize a new intake questionnaire submission header in draft status",
)
def create_intake_submission(
    payload: IntakeSubmissionCreateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    sub = service.create_submission(
        principal=principal,
        intake_form_id=payload.intake_form_id,
        relationship_id=payload.relationship_id,
    )
    return success_response(data=sub, status_code=status.HTTP_201_CREATED)


@intake_router.get(
    "/submissions/{id}",
    response_model=StandardResponse[IntakeSubmissionDetailDTO],
    summary="Retrieve intake submission and responses",
)
def get_intake_submission(
    id: UUID,
    access_reason: Optional[str] = Query(None, description="Clinical justification required for non-client access"),
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    sub = service.get_submission(
        submission_id=id,
        principal=principal,
        access_reason=access_reason,
    )
    return success_response(data=sub)


@intake_router.patch(
    "/submissions/{id}/answers",
    response_model=StandardResponse[AutosaveResultDTO],
    summary="Incrementally save draft answers to intake questionnaire",
)
def autosave_intake_answers(
    id: UUID,
    payload: IntakeAnswersUpdateDTO,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    saved_count = service.autosave_answers(
        submission_id=id,
        principal=principal,
        answers=payload.answers,
    )
    from datetime import datetime, timezone
    result = AutosaveResultDTO(
        submission_id=id,
        saved_count=saved_count,
        last_saved_at=datetime.now(timezone.utc),
    )
    return success_response(data=result)


@intake_router.post(
    "/submissions/{id}/submit",
    response_model=StandardResponse[IntakeSubmissionDTO],
    summary="Finalize and submit completed questionnaire (Locks responses permanently)",
)
def finalize_intake_submission(
    id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    sub = service.finalize_submission(submission_id=id, principal=principal)
    return success_response(data=sub)


@intake_router.post(
    "/submissions/{id}/review",
    response_model=StandardResponse[IntakeSubmissionDTO],
    summary="Professional marks intake questionnaire as reviewed",
)
def mark_intake_submission_reviewed(
    id: UUID,
    payload: Optional[IntakeReviewRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = IntakeService(db)
    notes = payload.clinical_review_notes if payload else None
    sub = service.mark_reviewed(submission_id=id, principal=principal, notes=notes)
    return success_response(data=sub)


# =============================================================================
# WS07.6: VERSIONED INFORMED CONSENT
# =============================================================================

@consents_router.get(
    "/types",
    response_model=StandardResponse[List[ConsentTypeWithVersionDTO]],
    summary="List all consent types with active published versions",
)
def list_consent_types_and_versions(
    db: Session = Depends(get_db),
):
    service = ConsentService(db)
    types = service.list_consent_types_with_versions()
    return success_response(data=types)


@consents_router.post(
    "/records",
    response_model=StandardResponse[ConsentRecordDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Record an affirmative informed consent grant",
)
def record_consent_grant(
    payload: ConsentRecordCreateDTO,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    ip_addr = request.client.host if request.client else "127.0.0.1"
    ua = request.headers.get("user-agent", "unknown")
    service = ConsentService(db)
    record = service.record_consent_grant(
        principal=principal,
        consent_version_id=payload.consent_version_id,
        ip_address=ip_addr,
        user_agent=ua,
    )
    return success_response(data=record, status_code=status.HTTP_201_CREATED)


@consents_router.get(
    "/records/verify",
    response_model=StandardResponse[ConsentVerificationDTO],
    summary="Verify whether all mandatory consents are satisfied for the authenticated caller",
)
def verify_consent_preconditions(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    service = ConsentService(db)
    result = service.verify_mandatory_consents(user_id=principal.id)
    return success_response(data=result)


@consents_router.post(
    "/records/{id}/withdraw",
    response_model=StandardResponse[ConsentRecordDTO],
    summary="Withdraw a previously granted consent",
)
def withdraw_consent(
    id: UUID,
    payload: Optional[ConsentWithdrawalRequest] = None,
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
    db: Session = Depends(get_db),
):
    reason = payload.withdrawal_reason if payload else None
    service = ConsentService(db)
    record = service.withdraw_consent(
        record_id=id,
        principal=principal,
        withdrawal_reason=reason,
    )
    return success_response(data=record)


# =============================================================================
# MASTER AGGREGATE ROUTER
# =============================================================================

router = APIRouter()
router.include_router(engagements_router)
router.include_router(intake_router)
router.include_router(consents_router)
router.include_router(sessions_router)

__all__ = [
    "router",
    "engagements_router",
    "intake_router",
    "consents_router",
    "sessions_router",
]
