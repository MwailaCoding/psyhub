"""Domain Services for Engagements, Intake & Consent Module."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import DomainException
from backend.app.modules.engagements.audit import record_sensitive_access
from backend.app.modules.engagements.interfaces import IEngagementsDomainService
from backend.app.modules.engagements.repository import (
    EngagementExtensionRepository,
    EngagementsRepository,
)
from backend.app.modules.engagements.schemas import (
    AdminSummaryCreateDTO,
    AdminSummaryDTO,
    ConsentRecordDTO,
    ConsentTypeWithVersionDTO,
    ConsentVerificationDTO,
    ConsentVersionDTO,
    FollowUpActivityCreateDTO,
    FollowUpActivityDTO,
    FollowUpActivityUpdateDTO,
    IntakeAnswerDTO,
    IntakeFormDetailDTO,
    IntakeFormSummaryDTO,
    IntakeQuestionDTO,
    IntakeSubmissionDetailDTO,
    IntakeSubmissionDTO,
    ObjectiveCreateDTO,
    ObjectiveDTO,
    ObjectiveUpdateDTO,
    QuestionTypeEnum,
    RelationshipDetailDTO,
    RelationshipSummaryDTO,
    ResourceAllocationCreateDTO,
    ResourceAllocationDTO,
    SubmissionStatusEnum,
    assert_no_clinical_ehr_terms,
)
from backend.app.modules.engagements.trigger_strategy import (
    ApprovedClinicalTriggerStrategy,
    BlockedTriggerStrategy,
    IRelationshipTriggerStrategy,
    RelationshipCreationBlockedException,
    get_active_trigger_strategy,
)
from psychhub_db.models.engagements import (
    ClientProfessionalRelationship,
    ConsentRecord,
    ConsentType,
    ConsentVersion,
    IntakeForm,
    IntakeQuestion,
    IntakeResponse,
    IntakeSubmission,
)
from psychhub_db.models.professionals import ProfessionalProfile


# =============================================================================
# DOMAIN EXCEPTIONS
# =============================================================================

class RelationshipNotFoundException(DomainException):
    def __init__(self, message: str = "Relationship not found.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="RELATIONSHIP_NOT_FOUND",
            message=message,
            details=details,
        )


class NotRelationshipParticipantException(DomainException):
    def __init__(self, message: str = "Caller is not an authorized participant of this relationship.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="NOT_RELATIONSHIP_PARTICIPANT",
            message=message,
            details=details,
        )


class InvalidStateTransitionException(DomainException):
    def __init__(self, message: str = "Invalid relationship state transition.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_STATUS_TRANSITION",
            message=message,
            details=details,
        )


class ActiveRelationshipAlreadyExistsException(DomainException):
    def __init__(self, message: str = "An active relationship already exists with this professional.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="ACTIVE_RELATIONSHIP_ALREADY_EXISTS",
            message=message,
            details=details,
        )


class IntakeFormNotFoundException(DomainException):
    def __init__(self, message: str = "Intake form template not found.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INTAKE_FORM_NOT_FOUND",
            message=message,
            details=details,
        )


class SubmissionNotFoundException(DomainException):
    def __init__(self, message: str = "Intake submission not found.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="SUBMISSION_NOT_FOUND",
            message=message,
            details=details,
        )


class SubmissionAlreadyFinalizedException(DomainException):
    def __init__(self, message: str = "Intake submission has already been finalized and locked against edits.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="SUBMISSION_ALREADY_FINALIZED",
            message=message,
            details=details,
        )


class MissingRequiredQuestionsException(DomainException):
    def __init__(self, message: str = "Missing answers for mandatory intake questions.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="MISSING_REQUIRED_QUESTIONS",
            message=message,
            details=details,
        )


class InvalidAnswerFormatException(DomainException):
    def __init__(self, message: str = "Answer format violates question schema validation.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_ANSWER_FORMAT",
            message=message,
            details=details,
        )


class ConsentVersionNotFoundException(DomainException):
    def __init__(self, message: str = "Consent version not found or inactive.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="CONSENT_VERSION_NOT_FOUND",
            message=message,
            details=details,
        )


class ConsentRecordNotFoundException(DomainException):
    def __init__(self, message: str = "Consent record not found.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="CONSENT_RECORD_NOT_FOUND",
            message=message,
            details=details,
        )


class ClinicalProcessNoteProhibitedException(DomainException):
    def __init__(self, message: str = "Prohibited clinical EHR process note or diagnostic coding detected.", details: Optional[Dict[str, Any]] = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="EHR_CLINICAL_NOTES_PROHIBITED",
            message=message,
            details=details,
        )


# =============================================================================
# ENGAGEMENT SERVICE (5-STATE MACHINE & GOVERNANCE)
# =============================================================================

class EngagementService:
    """Manages the therapeutic relationship lifecycle across its 5 canonical states.

    Canonical states:
    1. draft / pending: Initial request awaiting signed approval or triage.
    2. active: Therapeutic bond established with clinical duty of care.
    3. paused: Temporarily dormant (vacation, medical hold); no new bookings allowed.
    4. closed: Formally terminated / discharged; archived under statutory retention.
    5. reopened: Care re-engagement bridge following closure.
    """

    SUPERVISORY_ROLES = {"super_admin", "clinical_director", "supervisor"}

    def __init__(
        self,
        db: Session,
        trigger_strategy: Optional[IRelationshipTriggerStrategy] = None,
    ) -> None:
        self.db = db
        self.repo = EngagementsRepository(db)
        self.trigger_strategy = trigger_strategy or get_active_trigger_strategy()

    def verify_participant_access(
        self,
        relationship: ClientProfessionalRelationship,
        principal: AuthenticatedPrincipal,
    ) -> None:
        """Enforces that the caller is either the client, assigned professional, or a supervisor."""
        # 1. Super-admin or clinical director bypass
        if any(principal.has_role(r) for r in self.SUPERVISORY_ROLES):
            return

        # 2. Check client user ID
        if relationship.client_user_id == principal.id:
            return

        # 3. Check professional user ID
        prof = self.db.scalars(
            select(ProfessionalProfile).where(ProfessionalProfile.id == relationship.professional_profile_id)
        ).first()
        if prof and prof.user_id == principal.id:
            return

        raise NotRelationshipParticipantException(
            message="Caller is not authorized to view or mutate this therapeutic relationship.",
            details={
                "relationship_id": str(relationship.id),
                "principal_id": str(principal.id),
            },
        )

    def list_relationships(
        self,
        principal: AuthenticatedPrincipal,
        status_filter: Optional[str] = None,
        page: int = 1,
        limit: int = 20,
    ) -> Tuple[List[RelationshipSummaryDTO], int]:
        """Lists relationships visible to the authenticated principal."""
        offset = (page - 1) * limit
        client_id: Optional[UUID] = None
        pro_profile_id: Optional[UUID] = None

        is_supervisor = any(principal.has_role(r) for r in self.SUPERVISORY_ROLES)
        if not is_supervisor:
            if principal.has_role("professional"):
                prof = self.db.scalars(
                    select(ProfessionalProfile).where(ProfessionalProfile.user_id == principal.id)
                ).first()
                if prof:
                    pro_profile_id = prof.id
                else:
                    client_id = principal.id
            else:
                client_id = principal.id

        entities, total = self.repo.list_relationships(
            client_user_id=client_id,
            professional_profile_id=pro_profile_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )

        dtos = [
            RelationshipSummaryDTO(
                id=e.id,
                client_user_id=e.client_user_id,
                professional_profile_id=e.professional_profile_id,
                status=e.status,
                established_at=e.established_at,
                terminated_at=e.terminated_at,
                created_at=e.created_at,
                updated_at=e.updated_at,
            )
            for e in entities
        ]
        return dtos, total

    def initiate_relationship(
        self,
        principal: AuthenticatedPrincipal,
        professional_profile_id: UUID,
        client_intake_notes: Optional[str] = None,
        preferred_modality: Optional[str] = None,
    ) -> RelationshipDetailDTO:
        """Attempt to initiate a therapeutic relationship.

        Strictly delegates to IRelationshipTriggerStrategy. Under APP-01 restriction,
        direct_api_create raises RelationshipCreationBlockedException (HTTP 403 Forbidden).
        """
        # Execute trigger via strategy (ApprovedClinicalTriggerStrategy blocks direct_api_create)
        rel = self.trigger_strategy.execute_trigger(
            trigger_event="direct_api_create",
            client_user_id=principal.id,
            professional_profile_id=professional_profile_id,
            client_intake_notes=client_intake_notes,
            preferred_modality=preferred_modality,
            db=self.db,
        )
        return self._to_detail_dto(rel)

    def get_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RelationshipDetailDTO:
        """Fetch relationship details by ID with participant guard."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)
        return self._to_detail_dto(rel)

    def accept_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RelationshipDetailDTO:
        """Professional accepts pending or reopened relationship, transitioning to 'active'."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)

        is_supervisor = any(principal.has_role(r) for r in self.SUPERVISORY_ROLES)
        if not is_supervisor and rel.client_user_id == principal.id:
            raise NotRelationshipParticipantException(
                message="Only the assigned professional or clinical supervisor can accept a therapeutic relationship.",
                details={"relationship_id": str(relationship_id)},
            )

        if rel.status not in ("pending", "draft", "reopened"):
            raise InvalidStateTransitionException(
                message=f"Cannot accept relationship in status '{rel.status}'. Must be pending or reopened.",
                details={"current_status": rel.status, "target_status": "active"},
            )

        rel.status = "active"
        rel.established_at = datetime.now(timezone.utc)
        self.repo.update_relationship(rel)
        return self._to_detail_dto(rel)

    def pause_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        pause_reason: str,
    ) -> RelationshipDetailDTO:
        """Transitions an active relationship to 'paused'."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)

        if rel.status != "active":
            raise InvalidStateTransitionException(
                message=f"Cannot pause relationship in status '{rel.status}'. Relationship must be active.",
                details={"current_status": rel.status, "target_status": "paused"},
            )

        rel.status = "paused"
        self.repo.update_relationship(rel)
        return self._to_detail_dto(rel)

    def resume_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> RelationshipDetailDTO:
        """Resumes a paused relationship back to 'active'."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)

        if rel.status != "paused":
            raise InvalidStateTransitionException(
                message=f"Cannot resume relationship in status '{rel.status}'. Relationship must be paused.",
                details={"current_status": rel.status, "target_status": "active"},
            )

        rel.status = "active"
        self.repo.update_relationship(rel)
        return self._to_detail_dto(rel)

    def close_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        reason: Optional[str] = None,
    ) -> RelationshipDetailDTO:
        """Formally terminates / closes a relationship from active, paused, or pending."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)

        if rel.status in ("closed", "terminated"):
            raise InvalidStateTransitionException(
                message="Relationship is already closed.",
                details={"current_status": rel.status},
            )

        rel.status = "closed"
        rel.terminated_at = datetime.now(timezone.utc)
        self.repo.update_relationship(rel)
        return self._to_detail_dto(rel)

    def reopen_relationship(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        reopen_reason: str,
    ) -> RelationshipDetailDTO:
        """Transitions a closed relationship to 'reopened' (or pending review)."""
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException(details={"relationship_id": str(relationship_id)})
        self.verify_participant_access(rel, principal)

        if rel.status not in ("closed", "terminated"):
            raise InvalidStateTransitionException(
                message=f"Cannot reopen relationship in status '{rel.status}'. Relationship must be closed.",
                details={"current_status": rel.status, "target_status": "reopened"},
            )

        rel.status = "reopened"
        rel.terminated_at = None
        self.repo.update_relationship(rel)
        return self._to_detail_dto(rel)

    # --- Collaborative Objectives ---

    def create_objective(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: ObjectiveCreateDTO,
    ) -> ObjectiveDTO:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        record = EngagementExtensionRepository.create_objective(
            relationship_id=relationship_id,
            title=dto.title,
            description=dto.description,
            target_date=dto.target_date,
            milestones=dto.milestones,
        )
        return ObjectiveDTO(**record)

    def list_objectives(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> List[ObjectiveDTO]:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        records = EngagementExtensionRepository.list_objectives(relationship_id)
        return [ObjectiveDTO(**r) for r in records]

    def update_objective(
        self,
        objective_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: ObjectiveUpdateDTO,
    ) -> ObjectiveDTO:
        obj = EngagementExtensionRepository.get_objective(objective_id)
        if not obj:
            raise DomainException(status_code=404, code="OBJECTIVE_NOT_FOUND", message="Objective not found.")
        rel = self.repo.get_relationship_by_id(obj["relationship_id"])
        if rel:
            self.verify_participant_access(rel, principal)

        updates = {}
        if dto.title is not None:
            updates["title"] = dto.title
        if dto.description is not None:
            updates["description"] = dto.description
        if dto.status is not None:
            updates["status"] = dto.status
        if dto.milestones is not None:
            updates["milestones"] = dto.milestones
        if dto.completed_milestones is not None:
            milestones = list(obj.get("milestones", []))
            for idx in dto.completed_milestones:
                if 0 <= idx < len(milestones):
                    milestones[idx]["completed"] = True
            updates["milestones"] = milestones

        updated = EngagementExtensionRepository.update_objective(objective_id, updates)
        return ObjectiveDTO(**updated)

    # --- Administrative Session Summaries (Strictly Non-EHR) ---

    def create_admin_summary(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: AdminSummaryCreateDTO,
    ) -> AdminSummaryDTO:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        # Prohibit non-EHR violations
        admin_notes = dto.administrative_notes or dto.administrative_summary or ""
        assert_no_clinical_ehr_terms(admin_notes, "administrative_notes")
        for idx, item in enumerate(dto.action_items or dto.client_action_items or []):
            assert_no_clinical_ehr_terms(item, f"action_items[{idx}]")

        record = EngagementExtensionRepository.create_admin_summary(
            relationship_id=relationship_id,
            session_id=dto.session_id,
            attendance_status=dto.attendance_status,
            administrative_notes=admin_notes,
            action_items=dto.action_items or dto.client_action_items,
            recommended_next_interval_days=dto.recommended_next_interval_days,
        )
        return AdminSummaryDTO(**record)

    def list_admin_summaries(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> List[AdminSummaryDTO]:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        records = EngagementExtensionRepository.list_admin_summaries(relationship_id)
        return [AdminSummaryDTO(**r) for r in records]

    def get_summary_by_session_id(
        self,
        session_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> AdminSummaryDTO:
        record = EngagementExtensionRepository.get_admin_summary_by_session_id(session_id)
        if not record:
            raise DomainException(status_code=404, code="SUMMARY_NOT_FOUND", message="Session summary not found.")
        rel = self.repo.get_relationship_by_id(record["relationship_id"])
        if rel:
            self.verify_participant_access(rel, principal)
        return AdminSummaryDTO(**record)

    # --- Follow-Up Activities ---

    def create_activity(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: FollowUpActivityCreateDTO,
    ) -> FollowUpActivityDTO:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        record = EngagementExtensionRepository.create_follow_up_activity(
            relationship_id=relationship_id,
            title=dto.title,
            instructions=dto.instructions,
            due_date=dto.due_date,
        )
        return FollowUpActivityDTO(**record)

    def list_activities(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> List[FollowUpActivityDTO]:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        records = EngagementExtensionRepository.list_follow_up_activities(relationship_id)
        return [FollowUpActivityDTO(**r) for r in records]

    def complete_activity(
        self,
        activity_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: FollowUpActivityUpdateDTO,
    ) -> FollowUpActivityDTO:
        act = EngagementExtensionRepository.get_follow_up_activity(activity_id)
        if not act:
            raise DomainException(status_code=404, code="ACTIVITY_NOT_FOUND", message="Activity not found.")
        rel = self.repo.get_relationship_by_id(act["relationship_id"])
        if rel:
            self.verify_participant_access(rel, principal)

        updates = {
            "status": dto.status or "completed",
            "client_reflections": dto.client_reflections,
        }
        updated = EngagementExtensionRepository.update_follow_up_activity(activity_id, updates)
        return FollowUpActivityDTO(**updated)

    # --- Shared Resources ---

    def share_resource(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
        dto: ResourceAllocationCreateDTO,
    ) -> ResourceAllocationDTO:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        record = EngagementExtensionRepository.create_resource_allocation(
            relationship_id=relationship_id,
            resource_id=dto.resource_id,
            shared_by_user_id=principal.id,
            therapist_note=dto.therapist_note,
        )
        return ResourceAllocationDTO(**record)

    def list_shared_resources(
        self,
        relationship_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> List[ResourceAllocationDTO]:
        rel = self.repo.get_relationship_by_id(relationship_id)
        if not rel:
            raise RelationshipNotFoundException()
        self.verify_participant_access(rel, principal)

        records = EngagementExtensionRepository.list_shared_resources(relationship_id)
        return [ResourceAllocationDTO(**r) for r in records]

    def _to_detail_dto(self, e: ClientProfessionalRelationship) -> RelationshipDetailDTO:
        return RelationshipDetailDTO(
            id=e.id,
            client_user_id=e.client_user_id,
            professional_profile_id=e.professional_profile_id,
            status=e.status,
            established_at=e.established_at,
            terminated_at=e.terminated_at,
            created_at=e.created_at,
            updated_at=e.updated_at,
        )


# =============================================================================
# INTAKE SERVICE (DYNAMIC QUESTIONNAIRES & IMMUTABLE SUBMISSIONS)
# =============================================================================

class IntakeService:
    """Manages dynamic JSONSchema intake questionnaires, responses, and immutable locking."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = EngagementsRepository(db)

    def list_forms(
        self,
        professional_profile_id: Optional[UUID] = None,
        is_active: Optional[bool] = True,
    ) -> List[IntakeFormSummaryDTO]:
        """Lists active questionnaire templates."""
        forms = self.repo.list_intake_forms(
            professional_profile_id=professional_profile_id,
            is_active=is_active,
        )
        dtos = []
        for f in forms:
            questions = self.repo.get_form_questions(f.id)
            dtos.append(
                IntakeFormSummaryDTO(
                    id=f.id,
                    professional_profile_id=f.professional_profile_id,
                    title=f.title,
                    description=f.description,
                    version=f.version,
                    is_active=f.is_active,
                    question_count=len(questions),
                    created_at=f.created_at,
                )
            )
        return dtos

    def get_form_schema(self, form_id: UUID) -> IntakeFormDetailDTO:
        """Retrieves questionnaire template with ordered questions."""
        form = self.repo.get_intake_form_by_id(form_id)
        if not form:
            raise IntakeFormNotFoundException(details={"form_id": str(form_id)})

        questions = self.repo.get_form_questions(form.id)
        q_dtos = [
            IntakeQuestionDTO(
                id=q.id,
                intake_form_id=q.intake_form_id,
                question_key=q.question_key,
                question_text=q.question_text,
                question_type=q.question_type,
                options=q.options,
                is_required=q.is_required,
                display_order=q.display_order,
            )
            for q in questions
        ]

        return IntakeFormDetailDTO(
            id=form.id,
            professional_profile_id=form.professional_profile_id,
            title=form.title,
            description=form.description,
            version=form.version,
            is_active=form.is_active,
            questions=q_dtos,
            created_at=form.created_at,
        )

    def create_submission(
        self,
        principal: AuthenticatedPrincipal,
        intake_form_id: UUID,
        relationship_id: Optional[UUID] = None,
    ) -> IntakeSubmissionDTO:
        """Creates a new draft questionnaire submission."""
        form = self.repo.get_intake_form_by_id(intake_form_id)
        if not form:
            raise IntakeFormNotFoundException(details={"form_id": str(intake_form_id)})

        sub = self.repo.create_submission(
            intake_form_id=intake_form_id,
            client_user_id=principal.id,
            relationship_id=relationship_id,
            submission_status="draft",
        )
        return self._to_submission_dto(sub)

    def get_submission(
        self,
        submission_id: UUID,
        principal: AuthenticatedPrincipal,
        access_reason: Optional[str] = None,
    ) -> IntakeSubmissionDetailDTO:
        """Retrieves intake submission and response details, verifying access authorization."""
        sub = self.repo.get_submission_by_id(submission_id)
        if not sub:
            raise SubmissionNotFoundException(details={"submission_id": str(submission_id)})

        # Ownership check: submitting client vs assigned professional vs supervisor
        is_client = sub.client_user_id == principal.id
        is_supervisor = any(principal.has_role(r) for r in ("super_admin", "safeguarding_officer", "clinical_director"))

        is_pro = False
        if sub.relationship_id:
            rel = self.repo.get_relationship_by_id(sub.relationship_id)
            if rel:
                prof = self.db.scalars(
                    select(ProfessionalProfile).where(ProfessionalProfile.id == rel.professional_profile_id)
                ).first()
                if prof and prof.user_id == principal.id:
                    is_pro = True

        if not (is_client or is_pro or is_supervisor):
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN_INTAKE_ACCESS",
                message="Caller is not authorized to inspect this intake questionnaire submission.",
            )

        # Non-clients must provide justification and log sensitive access
        if not is_client:
            if not access_reason or len(access_reason.strip()) < 10:
                raise DomainException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="ACCESS_REASON_REQUIRED",
                    message="Access reason must be supplied with at least 10 characters for clinical audit logging.",
                )
            record_sensitive_access(
                db=self.db,
                actor_user_id=principal.id,
                actor_role=principal.primary_role,
                target_data_domain="intake",
                target_record_id=sub.id,
                access_reason=access_reason.strip(),
                action_type="read",
            )

        responses = self.repo.get_submission_responses(sub.id)
        resp_dtos = [
            IntakeAnswerDTO(
                question_id=r.question_id,
                response_value=r.response_value,
            )
            for r in responses
        ]

        return IntakeSubmissionDetailDTO(
            id=sub.id,
            intake_form_id=sub.intake_form_id,
            client_user_id=sub.client_user_id,
            relationship_id=sub.relationship_id,
            submission_status=sub.submission_status,
            submitted_at=sub.submitted_at,
            reviewed_at=sub.reviewed_at,
            reviewed_by_user_id=sub.reviewed_by_user_id,
            responses=resp_dtos,
        )

    def autosave_answers(
        self,
        submission_id: UUID,
        principal: AuthenticatedPrincipal,
        answers: List[IntakeAnswerDTO],
    ) -> int:
        """Incrementally saves draft answers to a submission."""
        sub = self.repo.get_submission_by_id(submission_id)
        if not sub:
            raise SubmissionNotFoundException(details={"submission_id": str(submission_id)})

        if sub.client_user_id != principal.id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN_INTAKE_ACCESS",
                message="Only the submitting client can update answers.",
            )

        # Immutability Check
        if sub.submission_status != "draft":
            raise SubmissionAlreadyFinalizedException(
                details={"submission_status": sub.submission_status}
            )

        # Validate and upsert each answer
        questions = {q.id: q for q in self.repo.get_form_questions(sub.intake_form_id)}
        saved_count = 0

        for ans in answers:
            q = questions.get(ans.question_id)
            if not q:
                continue
            self._validate_answer_schema(q, ans.response_value)
            self.repo.upsert_intake_response(
                submission_id=sub.id,
                question_id=ans.question_id,
                response_value=ans.response_value,
            )
            saved_count += 1

        return saved_count

    def finalize_submission(
        self,
        submission_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> IntakeSubmissionDTO:
        """Finalizes and locks submission permanently. Validates all mandatory questions."""
        sub = self.repo.get_submission_by_id(submission_id)
        if not sub:
            raise SubmissionNotFoundException(details={"submission_id": str(submission_id)})

        if sub.client_user_id != principal.id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN_INTAKE_ACCESS",
                message="Only the submitting client can finalize their questionnaire.",
            )

        if sub.submission_status != "draft":
            raise SubmissionAlreadyFinalizedException(
                details={"submission_status": sub.submission_status}
            )

        # Check required questions
        questions = self.repo.get_form_questions(sub.intake_form_id)
        existing_responses = {r.question_id: r for r in self.repo.get_submission_responses(sub.id)}

        missing = []
        for q in questions:
            if q.is_required:
                resp = existing_responses.get(q.id)
                if not resp or not resp.response_value or not resp.response_value.strip():
                    missing.append(q.question_key)

        if missing:
            raise MissingRequiredQuestionsException(
                message=f"Mandatory questions not answered: {', '.join(missing)}",
                details={"missing_questions": missing},
            )

        # Lock submission
        sub.submission_status = "submitted"
        sub.submitted_at = datetime.now(timezone.utc)
        self.repo.update_submission(sub)
        return self._to_submission_dto(sub)

    def mark_reviewed(
        self,
        submission_id: UUID,
        principal: AuthenticatedPrincipal,
        notes: Optional[str] = None,
    ) -> IntakeSubmissionDTO:
        """Professional marks intake as reviewed."""
        sub = self.repo.get_submission_by_id(submission_id)
        if not sub:
            raise SubmissionNotFoundException(details={"submission_id": str(submission_id)})

        is_supervisor = any(principal.has_role(r) for r in ("super_admin", "clinical_director"))
        is_authorized_pro = False
        if sub.relationship_id:
            rel = self.repo.get_relationship_by_id(sub.relationship_id)
            if rel:
                prof = self.db.scalars(
                    select(ProfessionalProfile).where(ProfessionalProfile.id == rel.professional_profile_id)
                ).first()
                if prof and prof.user_id == principal.id:
                    is_authorized_pro = True
        elif principal.has_role("professional"):
            is_authorized_pro = True

        if not (is_authorized_pro or is_supervisor):
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN_INTAKE_REVIEW",
                message="Only an authorized practitioner or clinical director may mark an intake submission reviewed.",
            )

        sub.submission_status = "reviewed"
        sub.reviewed_at = datetime.now(timezone.utc)
        sub.reviewed_by_user_id = principal.id
        self.repo.update_submission(sub)
        return self._to_submission_dto(sub)

    def _validate_answer_schema(self, question: IntakeQuestion, value: str) -> None:
        """Validates response value string against the 7 supported question types."""
        qtype = question.question_type.lower()

        if qtype == QuestionTypeEnum.BOOLEAN:
            val_clean = value.strip().lower()
            if val_clean not in ("true", "false", "1", "0", "yes", "no"):
                raise InvalidAnswerFormatException(
                    message=f"Question '{question.question_key}' expects a boolean value ('true'/'false').",
                    details={"question_key": question.question_key, "value": value},
                )

        elif qtype == QuestionTypeEnum.NUMBER:
            try:
                float(value.strip())
            except ValueError:
                raise InvalidAnswerFormatException(
                    message=f"Question '{question.question_key}' expects a numeric value.",
                    details={"question_key": question.question_key, "value": value},
                )

        elif qtype == QuestionTypeEnum.DATE:
            try:
                date.fromisoformat(value.strip())
            except ValueError:
                raise InvalidAnswerFormatException(
                    message=f"Question '{question.question_key}' expects an ISO date (YYYY-MM-DD).",
                    details={"question_key": question.question_key, "value": value},
                )

        elif qtype == QuestionTypeEnum.LIKERT_SCALE:
            try:
                int_val = int(value.strip())
            except ValueError:
                raise InvalidAnswerFormatException(
                    message=f"Question '{question.question_key}' expects an integer Likert scale value.",
                    details={"question_key": question.question_key, "value": value},
                )
            # Check min/max from options if available
            if question.options:
                try:
                    opts = json.loads(question.options)
                    min_val = opts.get("min_val", 1)
                    max_val = opts.get("max_val", 5)
                    if not (min_val <= int_val <= max_val):
                        raise InvalidAnswerFormatException(
                            message=f"Question '{question.question_key}' value {int_val} out of range [{min_val}, {max_val}].",
                            details={"question_key": question.question_key, "value": value},
                        )
                except (json.JSONDecodeError, TypeError):
                    pass

        elif qtype == QuestionTypeEnum.SINGLE_CHOICE:
            if question.options:
                try:
                    opts = json.loads(question.options)
                    valid_values = {
                        item["value"] if isinstance(item, dict) and "value" in item else str(item)
                        for item in opts
                    }
                    if valid_values and value.strip() not in valid_values:
                        raise InvalidAnswerFormatException(
                            message=f"Value '{value}' is not an allowed single-choice option.",
                            details={"question_key": question.question_key, "allowed_options": list(valid_values)},
                        )
                except (json.JSONDecodeError, TypeError):
                    pass

        elif qtype == QuestionTypeEnum.MULTI_CHOICE:
            if question.options:
                try:
                    opts = json.loads(question.options)
                    valid_values = {
                        item["value"] if isinstance(item, dict) and "value" in item else str(item)
                        for item in opts
                    }
                    if valid_values:
                        # Value can be json list or comma-separated
                        try:
                            selected = json.loads(value)
                            if not isinstance(selected, list):
                                selected = [s.strip() for s in value.split(",")]
                        except json.JSONDecodeError:
                            selected = [s.strip() for s in value.split(",")]

                        for item in selected:
                            if item not in valid_values:
                                raise InvalidAnswerFormatException(
                                    message=f"Value '{item}' is not an allowed multi-choice option.",
                                    details={"question_key": question.question_key, "allowed_options": list(valid_values)},
                                )
                except (json.JSONDecodeError, TypeError):
                    pass

    def _to_submission_dto(self, s: IntakeSubmission) -> IntakeSubmissionDTO:
        return IntakeSubmissionDTO(
            id=s.id,
            intake_form_id=s.intake_form_id,
            client_user_id=s.client_user_id,
            relationship_id=s.relationship_id,
            submission_status=s.submission_status,
            submitted_at=s.submitted_at,
            reviewed_at=s.reviewed_at,
            reviewed_by_user_id=s.reviewed_by_user_id,
        )


# =============================================================================
# INFORMED CONSENT SERVICE
# =============================================================================

class ConsentService:
    """Manages versioned informed consent capture, verification, and withdrawal."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = EngagementsRepository(db)

    def list_consent_types_with_versions(self) -> List[ConsentTypeWithVersionDTO]:
        """Lists all consent types with their active published versions."""
        types = self.repo.list_consent_types()
        result = []
        for ct in types:
            latest_v = self.repo.get_latest_published_version(ct.id)
            v_dto = None
            if latest_v:
                v_dto = ConsentVersionDTO(
                    id=latest_v.id,
                    consent_type_id=latest_v.consent_type_id,
                    version_number=latest_v.version_number,
                    title=latest_v.title,
                    content_text=latest_v.content_text,
                    effective_from=latest_v.effective_from,
                    effective_to=latest_v.effective_to,
                    is_published=latest_v.is_published,
                )
            result.append(
                ConsentTypeWithVersionDTO(
                    id=ct.id,
                    consent_type_code=ct.code,
                    name=ct.name,
                    description=ct.description,
                    is_mandatory=ct.is_mandatory,
                    current_version=v_dto,
                )
            )
        return result

    def record_consent_grant(
        self,
        principal: AuthenticatedPrincipal,
        consent_version_id: UUID,
        ip_address: str,
        user_agent: Optional[str] = None,
    ) -> ConsentRecordDTO:
        """Affirmatively grants consent to a published version."""
        cv = self.repo.get_consent_version_by_id(consent_version_id)
        if not cv or not cv.is_published:
            raise ConsentVersionNotFoundException(
                details={"consent_version_id": str(consent_version_id)}
            )

        # Check existing record
        existing = self.repo.get_user_consent_for_version(principal.id, consent_version_id)
        if existing and existing.status == "granted":
            # Already actively granted
            return self._to_record_dto(existing)

        record = self.repo.create_consent_record(
            user_id=principal.id,
            consent_version_id=consent_version_id,
            ip_address=ip_address,
            user_agent=user_agent,
            status="granted",
        )
        return self._to_record_dto(record)

    def withdraw_consent(
        self,
        record_id: UUID,
        principal: AuthenticatedPrincipal,
        withdrawal_reason: Optional[str] = None,
    ) -> ConsentRecordDTO:
        """Withdraws a previously granted consent."""
        record = self.repo.get_consent_record_by_id(record_id)
        if not record:
            raise ConsentRecordNotFoundException(details={"record_id": str(record_id)})

        if record.user_id != principal.id:
            raise DomainException(
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN_CONSENT_WITHDRAWAL",
                message="Cannot withdraw consent record belonging to another user.",
            )

        record.status = "withdrawn"
        record.withdrawn_at = datetime.now(timezone.utc)
        self.repo.update_consent_record(record)
        return self._to_record_dto(record)

    def verify_mandatory_consents(self, user_id: UUID) -> ConsentVerificationDTO:
        """Verifies whether all published mandatory consents are satisfied by the user."""
        all_types = self.repo.list_consent_types()
        active_records = {r.consent_version_id: r for r in self.repo.get_active_consent_records(user_id)}

        pending = []
        for ct in all_types:
            if not ct.is_mandatory:
                continue
            latest_v = self.repo.get_latest_published_version(ct.id)
            if not latest_v:
                continue
            rec = active_records.get(latest_v.id)
            if not rec or rec.status != "granted":
                pending.append(ct.code)

        return ConsentVerificationDTO(
            all_satisfied=(len(pending) == 0),
            pending_consents=pending,
        )

    def _to_record_dto(self, r: ConsentRecord) -> ConsentRecordDTO:
        return ConsentRecordDTO(
            id=r.id,
            user_id=r.user_id,
            consent_version_id=r.consent_version_id,
            status=r.status,
            granted_at=r.granted_at,
            withdrawn_at=r.withdrawn_at,
            ip_address=r.ip_address,
            user_agent=r.user_agent,
        )


# =============================================================================
# DOMAIN SERVICE CONTRACT IMPLEMENTATION
# =============================================================================

class EngagementsDomainService(IEngagementsDomainService):
    """Implementation of IEngagementsDomainService contract for cross-module integration."""

    def __init__(
        self,
        db: Session,
        trigger_strategy: Optional[IRelationshipTriggerStrategy] = None,
    ) -> None:
        self.db = db
        self.repo = EngagementsRepository(db)
        self.trigger_strategy = trigger_strategy or get_active_trigger_strategy()

    def verify_relationship_active(
        self, client_user_id: UUID, professional_profile_id: UUID
    ) -> bool:
        rel = self.repo.get_relationship_between(client_user_id, professional_profile_id)
        return rel is not None and rel.status == "active"

    def get_client_consent_status(
        self, client_user_id: UUID, consent_type_code: str
    ) -> bool:
        ct = self.repo.get_consent_type_by_code(consent_type_code)
        if not ct:
            return False
        latest_v = self.repo.get_latest_published_version(ct.id)
        if not latest_v:
            return False
        record = self.repo.get_user_consent_for_version(client_user_id, latest_v.id)
        return record is not None and record.status == "granted"

    def execute_relationship_trigger(
        self,
        trigger_event: str,
        client_user_id: UUID,
        professional_profile_id: UUID,
        **kwargs: Any,
    ) -> Optional[ClientProfessionalRelationship]:
        """Executes a relationship creation trigger.

        Under APP-01 restriction, non-clinical triggers raise
        RelationshipCreationBlockedException (HTTP 403 Forbidden).
        """
        kwargs.setdefault("db", self.db)
        return self.trigger_strategy.execute_trigger(
            trigger_event=trigger_event,
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            **kwargs,
        )

    def get_relationship_by_id(
        self, relationship_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        return self.repo.get_relationship_by_id(relationship_id)


__all__ = [
    "EngagementService",
    "IntakeService",
    "ConsentService",
    "EngagementsDomainService",
    "RelationshipNotFoundException",
    "NotRelationshipParticipantException",
    "InvalidStateTransitionException",
    "ActiveRelationshipAlreadyExistsException",
    "IntakeFormNotFoundException",
    "SubmissionNotFoundException",
    "SubmissionAlreadyFinalizedException",
    "MissingRequiredQuestionsException",
    "InvalidAnswerFormatException",
    "ConsentVersionNotFoundException",
    "ConsentRecordNotFoundException",
    "ClinicalProcessNoteProhibitedException",
]
