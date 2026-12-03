"""SQLAlchemy Repository for Engagements, Intake & Consent Module."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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


class EngagementsRepository:
    """Repository handling database operations for the Engagements domain."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # =========================================================================
    # RELATIONSHIPS
    # =========================================================================

    def get_relationship_by_id(self, relationship_id: UUID) -> Optional[ClientProfessionalRelationship]:
        """Fetch relationship by primary key."""
        stmt = select(ClientProfessionalRelationship).where(ClientProfessionalRelationship.id == relationship_id)
        return self.db.scalars(stmt).first()

    def get_relationship_between(
        self, client_user_id: UUID, professional_profile_id: UUID
    ) -> Optional[ClientProfessionalRelationship]:
        """Fetch relationship between a specific client and professional."""
        stmt = select(ClientProfessionalRelationship).where(
            ClientProfessionalRelationship.client_user_id == client_user_id,
            ClientProfessionalRelationship.professional_profile_id == professional_profile_id,
        )
        return self.db.scalars(stmt).first()

    def list_relationships(
        self,
        client_user_id: Optional[UUID] = None,
        professional_profile_id: Optional[UUID] = None,
        status: Optional[str] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[ClientProfessionalRelationship], int]:
        """List relationships matching filter criteria with total count."""
        conditions = []
        if client_user_id is not None:
            conditions.append(ClientProfessionalRelationship.client_user_id == client_user_id)
        if professional_profile_id is not None:
            conditions.append(ClientProfessionalRelationship.professional_profile_id == professional_profile_id)
        if status is not None:
            conditions.append(ClientProfessionalRelationship.status == status)

        count_stmt = select(func.count(ClientProfessionalRelationship.id))
        if conditions:
            count_stmt = count_stmt.where(*conditions)
        total = self.db.scalar(count_stmt) or 0

        data_stmt = (
            select(ClientProfessionalRelationship)
            .where(*conditions)
            .order_by(ClientProfessionalRelationship.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = list(self.db.scalars(data_stmt).all())
        return items, total

    def create_relationship(
        self,
        client_user_id: UUID,
        professional_profile_id: UUID,
        status: str = "pending",
        established_at: Optional[datetime] = None,
    ) -> ClientProfessionalRelationship:
        """Persist a new therapeutic relationship."""
        now = datetime.now(timezone.utc)
        rel = ClientProfessionalRelationship(
            id=uuid.uuid4(),
            client_user_id=client_user_id,
            professional_profile_id=professional_profile_id,
            status=status,
            established_at=established_at or now,
            created_at=now,
            updated_at=now,
        )
        self.db.add(rel)
        self.db.flush()
        return rel

    def update_relationship(self, relationship: ClientProfessionalRelationship) -> ClientProfessionalRelationship:
        """Update existing relationship entity."""
        relationship.updated_at = datetime.now(timezone.utc)
        self.db.add(relationship)
        self.db.flush()
        return relationship

    # =========================================================================
    # DYNAMIC INTAKE FORMS & QUESTIONS
    # =========================================================================

    def get_intake_form_by_id(self, form_id: UUID) -> Optional[IntakeForm]:
        """Fetch intake questionnaire template by UUID."""
        stmt = select(IntakeForm).where(IntakeForm.id == form_id)
        return self.db.scalars(stmt).first()

    def list_intake_forms(
        self,
        professional_profile_id: Optional[UUID] = None,
        is_active: Optional[bool] = None,
    ) -> List[IntakeForm]:
        """List intake questionnaire forms."""
        stmt = select(IntakeForm)
        conditions = []
        if professional_profile_id is not None:
            # Practitioner custom forms or platform default forms
            conditions.append(
                (IntakeForm.professional_profile_id == professional_profile_id)
                | (IntakeForm.professional_profile_id.is_(None))
            )
        if is_active is not None:
            conditions.append(IntakeForm.is_active == is_active)

        if conditions:
            stmt = stmt.where(*conditions)

        stmt = stmt.order_by(IntakeForm.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def get_form_questions(self, form_id: UUID) -> List[IntakeQuestion]:
        """Fetch all constituent questions for a form, ordered by display_order."""
        stmt = (
            select(IntakeQuestion)
            .where(IntakeQuestion.intake_form_id == form_id)
            .order_by(IntakeQuestion.display_order.asc())
        )
        return list(self.db.scalars(stmt).all())

    def create_intake_form(
        self,
        title: str,
        description: Optional[str] = None,
        professional_profile_id: Optional[UUID] = None,
        version: int = 1,
        is_active: bool = True,
    ) -> IntakeForm:
        """Create a new intake form template."""
        now = datetime.now(timezone.utc)
        form = IntakeForm(
            id=uuid.uuid4(),
            professional_profile_id=professional_profile_id,
            title=title,
            description=description,
            version=version,
            is_active=is_active,
            created_at=now,
        )
        self.db.add(form)
        self.db.flush()
        return form

    def create_intake_question(
        self,
        intake_form_id: UUID,
        question_key: str,
        question_text: str,
        question_type: str = "text",
        options: Optional[str] = "[]",
        is_required: bool = True,
        display_order: int = 1,
    ) -> IntakeQuestion:
        """Add a question to an intake form."""
        q = IntakeQuestion(
            id=uuid.uuid4(),
            intake_form_id=intake_form_id,
            question_key=question_key,
            question_text=question_text,
            question_type=question_type,
            options=options,
            is_required=is_required,
            display_order=display_order,
        )
        self.db.add(q)
        self.db.flush()
        return q

    # =========================================================================
    # INTAKE SUBMISSIONS & RESPONSES
    # =========================================================================

    def get_submission_by_id(self, submission_id: UUID) -> Optional[IntakeSubmission]:
        """Fetch submission header by UUID."""
        stmt = select(IntakeSubmission).where(IntakeSubmission.id == submission_id)
        return self.db.scalars(stmt).first()

    def create_submission(
        self,
        intake_form_id: UUID,
        client_user_id: UUID,
        relationship_id: Optional[UUID] = None,
        submission_status: str = "draft",
    ) -> IntakeSubmission:
        """Create a new intake submission header."""
        now = datetime.now(timezone.utc)
        sub = IntakeSubmission(
            id=uuid.uuid4(),
            intake_form_id=intake_form_id,
            client_user_id=client_user_id,
            relationship_id=relationship_id,
            submission_status=submission_status,
            submitted_at=now,
        )
        self.db.add(sub)
        self.db.flush()
        return sub

    def get_submission_responses(self, submission_id: UUID) -> List[IntakeResponse]:
        """Fetch all responses belonging to a submission."""
        stmt = (
            select(IntakeResponse)
            .where(IntakeResponse.submission_id == submission_id)
            .order_by(IntakeResponse.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def upsert_intake_response(
        self,
        submission_id: UUID,
        question_id: UUID,
        response_value: str,
    ) -> IntakeResponse:
        """Upsert an answer to an intake question, enforcing uq_intake_resp_sub_q."""
        # Check existing answer
        stmt = select(IntakeResponse).where(
            IntakeResponse.submission_id == submission_id,
            IntakeResponse.question_id == question_id,
        )
        existing = self.db.scalars(stmt).first()
        if existing:
            existing.response_value = response_value
            self.db.flush()
            return existing

        # Attempt insert with savepoint protection against race conditions
        try:
            with self.db.begin_nested():
                resp = IntakeResponse(
                    id=uuid.uuid4(),
                    submission_id=submission_id,
                    question_id=question_id,
                    response_value=response_value,
                    created_at=datetime.now(timezone.utc),
                )
                self.db.add(resp)
                self.db.flush()
                return resp
        except IntegrityError:
            # In case another concurrent transaction inserted the same (submission_id, question_id)
            existing_after_conflict = self.db.scalars(stmt).first()
            if existing_after_conflict:
                existing_after_conflict.response_value = response_value
                self.db.flush()
                return existing_after_conflict
            raise

    def update_submission(self, submission: IntakeSubmission) -> IntakeSubmission:
        """Update submission record status or review metadata."""
        self.db.add(submission)
        self.db.flush()
        return submission

    # =========================================================================
    # VERSIONED INFORMED CONSENT
    # =========================================================================

    def list_consent_types(self) -> List[ConsentType]:
        """List all defined consent types."""
        stmt = select(ConsentType).order_by(ConsentType.name.asc())
        return list(self.db.scalars(stmt).all())

    def get_consent_type_by_code(self, code: str) -> Optional[ConsentType]:
        """Fetch consent type by unique code."""
        stmt = select(ConsentType).where(ConsentType.code == code)
        return self.db.scalars(stmt).first()

    def get_consent_type_by_id(self, consent_type_id: UUID) -> Optional[ConsentType]:
        """Fetch consent type by UUID."""
        stmt = select(ConsentType).where(ConsentType.id == consent_type_id)
        return self.db.scalars(stmt).first()

    def get_latest_published_version(self, consent_type_id: UUID) -> Optional[ConsentVersion]:
        """Fetch the current published version for a consent type."""
        now = datetime.now(timezone.utc)
        stmt = (
            select(ConsentVersion)
            .where(
                ConsentVersion.consent_type_id == consent_type_id,
                ConsentVersion.is_published == True,
                ConsentVersion.effective_from <= now,
                (ConsentVersion.effective_to.is_(None) | (ConsentVersion.effective_to >= now)),
            )
            .order_by(ConsentVersion.effective_from.desc())
        )
        return self.db.scalars(stmt).first()

    def get_consent_version_by_id(self, version_id: UUID) -> Optional[ConsentVersion]:
        """Fetch consent version by UUID."""
        stmt = select(ConsentVersion).where(ConsentVersion.id == version_id)
        return self.db.scalars(stmt).first()

    def create_consent_type(
        self,
        code: str,
        name: str,
        description: str,
        is_mandatory: bool = True,
    ) -> ConsentType:
        """Create a new consent type definition."""
        ct = ConsentType(
            id=uuid.uuid4(),
            code=code,
            name=name,
            description=description,
            is_mandatory=is_mandatory,
        )
        self.db.add(ct)
        self.db.flush()
        return ct

    def create_consent_version(
        self,
        consent_type_id: UUID,
        version_number: str,
        title: str,
        content_text: str,
        effective_from: Optional[datetime] = None,
        is_published: bool = True,
    ) -> ConsentVersion:
        """Publish a new version of a consent type."""
        cv = ConsentVersion(
            id=uuid.uuid4(),
            consent_type_id=consent_type_id,
            version_number=version_number,
            title=title,
            content_text=content_text,
            effective_from=effective_from or datetime.now(timezone.utc),
            is_published=is_published,
        )
        self.db.add(cv)
        self.db.flush()
        return cv

    def create_consent_record(
        self,
        user_id: UUID,
        consent_version_id: UUID,
        ip_address: str,
        user_agent: Optional[str] = None,
        status: str = "granted",
    ) -> ConsentRecord:
        """Capture an affirmative consent grant."""
        now = datetime.now(timezone.utc)
        record = ConsentRecord(
            id=uuid.uuid4(),
            user_id=user_id,
            consent_version_id=consent_version_id,
            status=status,
            granted_at=now,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get_consent_record_by_id(self, record_id: UUID) -> Optional[ConsentRecord]:
        """Fetch consent record by UUID."""
        stmt = select(ConsentRecord).where(ConsentRecord.id == record_id)
        return self.db.scalars(stmt).first()

    def get_user_consent_for_version(
        self, user_id: UUID, consent_version_id: UUID
    ) -> Optional[ConsentRecord]:
        """Check if user has a record for the specified consent version."""
        stmt = (
            select(ConsentRecord)
            .where(
                ConsentRecord.user_id == user_id,
                ConsentRecord.consent_version_id == consent_version_id,
            )
            .order_by(ConsentRecord.granted_at.desc())
        )
        return self.db.scalars(stmt).first()

    def get_active_consent_records(self, user_id: UUID) -> List[ConsentRecord]:
        """Fetch all currently active ('granted') consent records for a user."""
        stmt = select(ConsentRecord).where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.status == "granted",
        )
        return list(self.db.scalars(stmt).all())

    def update_consent_record(self, record: ConsentRecord) -> ConsentRecord:
        """Update consent record (e.g. withdrawal)."""
        self.db.add(record)
        self.db.flush()
        return record


# =============================================================================
# SUPPLEMENTARY ENGAGEMENT EXTENSIONS REPOSITORY (NON-EHR)
# =============================================================================

class EngagementExtensionRepository:
    """Thread-safe application-tier repository for supplementary non-EHR engagement artifacts.

    Manages Objectives, Administrative Session Summaries, Follow-up Activities,
    and Shared Psychoeducational Resources in alignment with the Phase 5 schema
    mapping strategy (database_entity_mapping_phase5.md §7).
    """

    _lock = Lock()
    _objectives: Dict[UUID, Dict[str, Any]] = {}
    _admin_summaries: Dict[UUID, Dict[str, Any]] = {}
    _follow_up_activities: Dict[UUID, Dict[str, Any]] = {}
    _shared_resources: Dict[UUID, Dict[str, Any]] = {}

    @classmethod
    def reset(cls) -> None:
        """Clear all stored extensions (useful for test isolation)."""
        with cls._lock:
            cls._objectives.clear()
            cls._admin_summaries.clear()
            cls._follow_up_activities.clear()
            cls._shared_resources.clear()

    # --- Objectives ---
    @classmethod
    def create_objective(
        cls,
        relationship_id: UUID,
        title: str,
        description: Optional[str] = None,
        target_date: Optional[str] = None,
        milestones: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        obj_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        record = {
            "id": obj_id,
            "relationship_id": relationship_id,
            "title": title,
            "description": description,
            "target_date": target_date,
            "status": "in_progress",
            "milestones": milestones or [],
            "created_at": now,
        }
        with cls._lock:
            cls._objectives[obj_id] = record
        return record

    @classmethod
    def get_objective(cls, objective_id: UUID) -> Optional[Dict[str, Any]]:
        with cls._lock:
            return cls._objectives.get(objective_id)

    @classmethod
    def list_objectives(cls, relationship_id: UUID) -> List[Dict[str, Any]]:
        with cls._lock:
            return [
                obj for obj in cls._objectives.values()
                if obj["relationship_id"] == relationship_id
            ]

    @classmethod
    def update_objective(cls, objective_id: UUID, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with cls._lock:
            obj = cls._objectives.get(objective_id)
            if not obj:
                return None
            for k, v in updates.items():
                if v is not None:
                    obj[k] = v
            return obj

    # --- Administrative Session Summaries ---
    @classmethod
    def create_admin_summary(
        cls,
        relationship_id: UUID,
        session_id: UUID,
        attendance_status: str,
        administrative_notes: str,
        action_items: Optional[List[str]] = None,
        recommended_next_interval_days: Optional[int] = None,
    ) -> Dict[str, Any]:
        summary_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        record = {
            "id": summary_id,
            "relationship_id": relationship_id,
            "session_id": session_id,
            "attendance_status": attendance_status,
            "administrative_notes": administrative_notes,
            "action_items": action_items or [],
            "recommended_next_interval_days": recommended_next_interval_days,
            "created_at": now,
        }
        with cls._lock:
            cls._admin_summaries[summary_id] = record
        return record

    @classmethod
    def get_admin_summary(cls, summary_id: UUID) -> Optional[Dict[str, Any]]:
        with cls._lock:
            return cls._admin_summaries.get(summary_id)

    @classmethod
    def get_admin_summary_by_session_id(cls, session_id: UUID) -> Optional[Dict[str, Any]]:
        with cls._lock:
            for summary in cls._admin_summaries.values():
                if summary["session_id"] == session_id:
                    return summary
            return None

    @classmethod
    def list_admin_summaries(cls, relationship_id: UUID) -> List[Dict[str, Any]]:
        with cls._lock:
            return [
                s for s in cls._admin_summaries.values()
                if s["relationship_id"] == relationship_id
            ]

    # --- Follow-Up Activities ---
    @classmethod
    def create_follow_up_activity(
        cls,
        relationship_id: UUID,
        title: str,
        instructions: str,
        due_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        act_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        record = {
            "id": act_id,
            "relationship_id": relationship_id,
            "title": title,
            "instructions": instructions,
            "due_date": due_date,
            "status": "pending",
            "client_reflections": None,
            "created_at": now,
        }
        with cls._lock:
            cls._follow_up_activities[act_id] = record
        return record

    @classmethod
    def get_follow_up_activity(cls, activity_id: UUID) -> Optional[Dict[str, Any]]:
        with cls._lock:
            return cls._follow_up_activities.get(activity_id)

    @classmethod
    def list_follow_up_activities(cls, relationship_id: UUID) -> List[Dict[str, Any]]:
        with cls._lock:
            return [
                a for a in cls._follow_up_activities.values()
                if a["relationship_id"] == relationship_id
            ]

    @classmethod
    def update_follow_up_activity(cls, activity_id: UUID, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with cls._lock:
            act = cls._follow_up_activities.get(activity_id)
            if not act:
                return None
            for k, v in updates.items():
                if v is not None:
                    act[k] = v
            return act

    # --- Shared Resources ---
    @classmethod
    def create_resource_allocation(
        cls,
        relationship_id: UUID,
        resource_id: UUID,
        shared_by_user_id: UUID,
        therapist_note: Optional[str] = None,
    ) -> Dict[str, Any]:
        alloc_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        record = {
            "id": alloc_id,
            "relationship_id": relationship_id,
            "resource_id": resource_id,
            "shared_by_user_id": shared_by_user_id,
            "therapist_note": therapist_note,
            "shared_at": now,
        }
        with cls._lock:
            cls._shared_resources[alloc_id] = record
        return record

    @classmethod
    def list_shared_resources(cls, relationship_id: UUID) -> List[Dict[str, Any]]:
        with cls._lock:
            return [
                r for r in cls._shared_resources.values()
                if r["relationship_id"] == relationship_id
            ]


__all__ = [
    "EngagementsRepository",
    "EngagementExtensionRepository",
]
