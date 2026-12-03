# Technical Investigation & Architecture Blueprint: Milestone M2 (Moderation & Platform Governance)

**Agent**: `explorer_m2_1`  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_1`  
**Milestone**: M2 (Moderation & Platform Governance — Features 11 & 12)  
**Target Models**: `ModerationCase`, `ModerationAction` (`psychhub_db.models.administration`)  
**Target Module**: `backend/app/modules/administration/`  
**Governing Specs**: `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`, `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md`, `docs/specifications/wave1_group_f/14_Authorization_Matrix.md`, `PROJECT.md`  

---

## 1. Observation

Direct code and database observations from workspace files:

### 1.1 Database Models & Migration Inspection
- **File**: `database/src/psychhub_db/models/administration/__init__.py`
  - `ModerationCase` (lines 412–459):
    ```python
    class ModerationCase(Base):
        __tablename__ = "moderation_cases"
        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        case_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
        content_type: Mapped[str] = mapped_column(String(32), nullable=False)
        content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
        reason: Mapped[str] = mapped_column(Text, nullable=False)
        reported_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
        status: Mapped[str] = mapped_column(String(32), default="pending_review", nullable=False)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
        actions: Mapped[list["ModerationAction"]] = relationship("ModerationAction", back_populates="case")
        __table_args__ = (
            CheckConstraint("content_type IN ('programme', 'lesson', 'resource', 'profile')", name="ck_mod_content_type"),
            CheckConstraint("status IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')", name="ck_mod_status"),
            Index("ix_mod_cases_content", "content_type", "content_id"),
            Index("ix_mod_cases_status", "status"),
        )
    ```
  - `ModerationAction` (lines 461–495):
    ```python
    class ModerationAction(Base):
        __tablename__ = "moderation_actions"
        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("moderation_cases.id", ondelete="CASCADE"), nullable=False)
        moderator_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
        action_type: Mapped[str] = mapped_column(String(32), nullable=False)
        reason: Mapped[str] = mapped_column(Text, nullable=False)
        performed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
        case: Mapped["ModerationCase"] = relationship("ModerationCase", back_populates="actions")
        __table_args__ = (
            CheckConstraint("action_type IN ('approve', 'reject', 'unpublish', 'warn', 'escalate')", name="ck_mod_action_type"),
        )
    ```
- **File**: `database/alembic/versions/031e6e8c762e_initial_schema.py`
  - Lines 393–410 confirm the physical PostgreSQL table `moderation_cases` with constraints `ck_moderation_cases_ck_mod_content_type`, `ck_moderation_cases_ck_mod_status`, unique constraint `uq_moderation_cases_case_reference`, and indexes `ix_mod_cases_content`, `ix_mod_cases_status`.
  - Lines 725–736 confirm `moderation_actions` table with foreign keys to `moderation_cases.id` (with `ondelete='CASCADE'`) and `users.id`, plus check constraint `ck_moderation_actions_ck_mod_action_type`.

### 1.2 Target Entities & Domain Invariants
- **File**: `database/src/psychhub_db/models/marketplace/__init__.py` (lines 31–100):
  - `Programme`: `publication_status` has check constraint `IN ('draft', 'published', 'archived', 'suspended')`.
  - `Module`: child of `Programme` (`programme_id`), `lessons` child of `Module`.
  - Non-destructive unpublishing invariant: `programme.publication_status = 'suspended'` must preserve all child modules and lessons.
- **File**: `database/src/psychhub_db/models/professionals/__init__.py` (lines 44–58):
  - `ProfessionalProfile`: `is_published: Mapped[bool]`.
  - Decoupled practice suspension invariant: suspending a profile sets `is_published = False` while strictly preserving `user.account_status = 'active'`.

### 1.3 Authorization Matrix & Operational Roles
- **File**: `docs/specifications/wave1_group_f/14_Authorization_Matrix.md` (lines 48–65):
  - `content_moderator` has permissions: `admin:programmes:review` (✓), `admin:programmes:takedown` (✓).
  - Prohibited roles: `client`, `professional`, `support_agent` receive HTTP 403 Forbidden.
- **File**: `backend/app/modules/administration/service.py` (lines 62–72):
  - `OPERATIONAL_STAFF_ROLES` includes `"content_moderator"`, `"compliance_officer"`, `"platform_admin"`.
- **File**: `backend/app/modules/administration/router.py` (lines 54–72):
  - `require_admin_roles(*allowed_roles)` function is already defined and enforces least-privilege role verification.

### 1.4 Existing E2E Test Baseline
- **File**: `backend/tests/e2e/test_group_f_e2e.py`:
  - Lines 473–508: `test_f11_f12_content_moderation_queues_and_assignment` validates `ModerationCase` intake, claiming (`status = "under_review"`), and `ModerationAction` recording (`action_type = "escalate"`).
  - Lines 1591–1634: `test_tier4_02_programme_moderation_takedown_with_curriculum_preservation` verifies moderation flag intake, claim, unpublishing takedown (`action_type = "unpublish"`, `programme.publication_status = "suspended"`, `mod_case.status = "removed"`), and curriculum hierarchy preservation (`assert len(programme.modules) == 1`, `assert len(programme.modules[0].lessons) == 1`).

### 1.5 Unit Test Harness Execution
- Executed: `& "database/venv/Scripts/pytest.exe" backend/tests/unit/test_f01_admin_rbac.py -v -k "test_superadmin"`
- Output: `3 passed, 31 deselected in 13.43s` against local PostgreSQL database. The test environment is fully functional.

---

## 2. Logic Chain

1. **Database Schema Constancy**:
   - Alembic migration `031e6e8c762e_initial_schema.py` and `psychhub_db.models.administration` already define `ModerationCase` and `ModerationAction`.
   - The tables possess explicit check constraints:
     - `content_type`: `'programme'`, `'lesson'`, `'resource'`, `'profile'`
     - `status`: `'pending_review'`, `'under_review'`, `'approved'`, `'rejected'`, `'removed'`
     - `action_type`: `'approve'`, `'reject'`, `'unpublish'`, `'warn'`, `'escalate'`
   - **Critical Deduction**: No database migration or DDL alteration is required or permitted. All features must operate strictly within these constraints.

2. **Case Claiming & Assignment State Transition**:
   - `ModerationCase` does *not* have an `assigned_moderator_user_id` column.
   - Per Doc 04 §2.2 and §2.3, claiming a case transitions `ModerationCase.status` from `'pending_review'` to `'under_review'`.
   - Because `ck_mod_action_type` does *not* contain `'claim'`, inserting an action with `action_type='claim'` into `moderation_actions` would trigger a database check constraint violation (`ck_mod_action_type`).
   - Therefore, claiming is recorded by:
     1. Updating `moderation_cases.status = 'under_review'`.
     2. Logging an immutable audit entry in `administrative_actions` with `target_type='moderation_case'`, `action_type='claim_moderation_case'`, and `admin_user_id=principal.id`.
     3. Tracking the claiming moderator in DTOs via the latest claiming audit entry or review action.

3. **Attributable Decisions & State Machine**:
   - When a moderator reviews a case and records an action, an immutable row is inserted into `moderation_actions`:
     - `case_id`: UUID
     - `moderator_user_id`: `principal.id`
     - `action_type`: one of `approve`, `reject`, `unpublish`, `warn`, `escalate`
     - `reason`: documented rationale (min length 10)
     - `performed_at`: UTC timestamp
   - The corresponding `ModerationCase.status` transitions as follows:
     - `approve` -> `status = 'approved'` (clears flag; content remains/becomes live)
     - `reject` -> `status = 'rejected'` (curriculum returned to draft or rejected)
     - `unpublish` -> `status = 'removed'` (triggers marketplace takedown)
     - `warn` -> `status = 'approved'` (flag dismissed, compliance warning issued to creator)
     - `escalate` -> `status = 'under_review'` (escalated to senior clinical/compliance review)

4. **Preservation Invariants**:
   - **Curriculum Preservation**: When `action_type == 'unpublish'` and `content_type == 'programme'`:
     `programmes.publication_status` is updated to `'suspended'`. Child `modules` and `lessons` are never deleted or unlinked. Existing enrolled students retain access.
   - **Identity Decoupling**: When `action_type == 'unpublish'` and `content_type == 'profile'`:
     `professional_profiles.is_published` is toggled to `False`. The practitioner's underlying user account (`users.account_status`) strictly remains `'active'`.
   - **Guardrails**: Moderation actions cannot modify clinical notes, diagnoses, or therapist relationships (APP-01), nor alter financial ledgers or issue refund transactions (APP-02).

5. **Code Architecture & File Ownership**:
   - Per `PROJECT.md` File Ownership Matrix:
     - `backend/app/modules/administration/moderation_service.py`: Dedicated service class `ModerationService` for M2 business logic.
     - `backend/app/modules/administration/schemas.py`: Pydantic request/response schemas for M2.
     - `backend/app/modules/administration/router.py`: FastAPI route handlers protected with `require_admin_roles("content_moderator", "compliance_officer", "platform_admin")`.
     - `backend/tests/unit/test_f02_moderation.py`: Dedicated unit test suite.

---

## 3. Caveats

1. **Polymorphic Target Content Verification**:
   - `content_id` is an unconstrained UUID in `moderation_cases` (no direct foreign key to multiple tables). The service layer must explicitly validate entity existence against `programmes`, `lessons`, or `professional_profiles` based on `content_type`. If an invalid or non-existent UUID is passed during intake, the service must reject the request with `NotFoundError`.
2. **Concurrent Claim Race Conditions**:
   - If two moderators simultaneously attempt to claim the same pending case, database row-level locking (`with_for_update()`) should be used in `ModerationService.claim_case` to guarantee that only the first caller successfully claims the case, while the second receives HTTP 409 Conflict (`ERR_CASE_ALREADY_CLAIMED`).
3. **Outbox Event Integration (Milestone M4 Boundary)**:
   - Moderation actions like course suspension or warnings emit domain events (e.g., `curriculum.programme.moderation_suspended`). While `ModerationService` records the status and administrative actions, external multi-channel notifications (email/SMS) are asynchronously dispatched by the M4 communication worker.

---

## 4. Conclusion & Actionable Implementation Recommendations

### 4.1 Exact Pydantic Schemas for `backend/app/modules/administration/schemas.py`

Append the following schemas to `schemas.py`:

```python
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
    case_reference: str = Field(..., description="Unique collision-resistant reference (e.g. MOD-20261112-001)")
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
```

---

### 4.2 Exact Service Methods for `backend/app/modules/administration/moderation_service.py`

Create `backend/app/modules/administration/moderation_service.py` with the following structure:

```python
"""Content Moderation & Platform Governance Domain Service (Milestone M2).

Implements Feature 11 (Content Moderation Queues) and Feature 12 (Moderation
Assignment & Review) with non-destructive takedown and curriculum preservation.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PsychHubAPIException,
)
from backend.app.modules.administration.schemas import (
    ModerationActionCreateRequest,
    ModerationActionDTO,
    ModerationCaseClaimResponseDTO,
    ModerationCaseCreateRequest,
    ModerationCaseDetailDTO,
    ModerationCaseDTO,
    ProgrammeTakedownRequest,
    ProgrammeTakedownResponseDTO,
)
from psychhub_db.models.administration import (
    AdministrativeAction,
    ModerationAction,
    ModerationCase,
)
from psychhub_db.models.marketplace import Lesson, Module, Programme
from psychhub_db.models.professionals import ProfessionalProfile


class ModerationService:
    """Domain service for managing content moderation queues, claiming, decisions, and takedowns."""

    @staticmethod
    def _generate_case_reference(db: Session) -> str:
        """Generates a collision-resistant unique moderation case reference (e.g. MOD-20261112-A1B2)."""
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        for _ in range(10):
            suffix = uuid.uuid4().hex[:6].upper()
            ref = f"MOD-{date_str}-{suffix}"
            exists = db.execute(
                select(ModerationCase.id).where(ModerationCase.case_reference == ref)
            ).scalar_one_or_none()
            if not exists:
                return ref
        raise PsychHubAPIException(status_code=500, code="ERR_REF_GEN_FAILED", message="Failed to generate case reference.")

    def create_case(
        self,
        db: Session,
        payload: ModerationCaseCreateRequest,
        reporter_id: Optional[UUID] = None,
    ) -> ModerationCaseDTO:
        """Ingests a new content moderation case, validating target content entity existence."""
        # 1. Validate content entity existence
        if payload.content_type == "programme":
            prog = db.get(Programme, payload.content_id)
            if not prog:
                raise NotFoundError(code="ERR_PROGRAMME_NOT_FOUND", message=f"Programme {payload.content_id} not found.")
        elif payload.content_type == "lesson":
            lesson = db.get(Lesson, payload.content_id)
            if not lesson:
                raise NotFoundError(code="ERR_LESSON_NOT_FOUND", message=f"Lesson {payload.content_id} not found.")
        elif payload.content_type == "profile":
            profile = db.get(ProfessionalProfile, payload.content_id)
            if not profile:
                raise NotFoundError(code="ERR_PROFILE_NOT_FOUND", message=f"Profile {payload.content_id} not found.")

        # 2. Create case
        ref = self._generate_case_reference(db)
        case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=ref,
            content_type=payload.content_type,
            content_id=payload.content_id,
            reason=payload.reason,
            reported_by_user_id=reporter_id or payload.reported_by_user_id,
            status="pending_review",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(case)
        db.flush()

        return ModerationCaseDTO(
            id=case.id,
            case_reference=case.case_reference,
            content_type=case.content_type,
            content_id=case.content_id,
            reason=case.reason,
            reported_by_user_id=case.reported_by_user_id,
            status=case.status,
            actions_count=0,
            current_reviewer_user_id=None,
            created_at=case.created_at,
            updated_at=case.updated_at,
        )

    def list_cases(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        content_type: Optional[str] = None,
        content_id: Optional[UUID] = None,
        search: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> Tuple[List[ModerationCaseDTO], int]:
        """Queries paginated content moderation cases matching filtering criteria."""
        stmt = select(ModerationCase)
        if status:
            stmt = stmt.where(ModerationCase.status == status)
        if content_type:
            stmt = stmt.where(ModerationCase.content_type == content_type)
        if content_id:
            stmt = stmt.where(ModerationCase.content_id == content_id)
        if search:
            s = f"%{search.strip()}%"
            stmt = stmt.where(or_(ModerationCase.case_reference.ilike(s), ModerationCase.reason.ilike(s)))
        if from_date:
            stmt = stmt.where(ModerationCase.created_at >= from_date)
        if to_date:
            stmt = stmt.where(ModerationCase.created_at <= to_date)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        cases = db.execute(
            stmt.order_by(ModerationCase.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        items: List[ModerationCaseDTO] = []
        for c in cases:
            actions_cnt = len(c.actions) if c.actions else 0
            reviewer_id = c.actions[-1].moderator_user_id if c.actions else None
            items.append(
                ModerationCaseDTO(
                    id=c.id,
                    case_reference=c.case_reference,
                    content_type=c.content_type,
                    content_id=c.content_id,
                    reason=c.reason,
                    reported_by_user_id=c.reported_by_user_id,
                    status=c.status,
                    actions_count=actions_cnt,
                    current_reviewer_user_id=reviewer_id,
                    created_at=c.created_at,
                    updated_at=c.updated_at,
                )
            )
        return items, total

    def get_case_detail(self, db: Session, case_id: UUID) -> ModerationCaseDetailDTO:
        """Retrieves complete moderation case detail with resolved content snapshot and history."""
        case = db.get(ModerationCase, case_id)
        if not case:
            raise NotFoundError(code="ERR_CASE_NOT_FOUND", message=f"Moderation case {case_id} not found.")

        # Resolve content metadata preview
        content_preview: Dict[str, Any] = {}
        if case.content_type == "programme":
            prog = db.get(Programme, case.content_id)
            if prog:
                content_preview = {
                    "title": prog.title,
                    "slug": prog.slug,
                    "publication_status": prog.publication_status,
                    "modules_count": len(prog.modules) if prog.modules else 0,
                    "creator_profile_id": str(prog.creator_profile_id),
                }
        elif case.content_type == "profile":
            prof = db.get(ProfessionalProfile, case.content_id)
            if prof:
                content_preview = {
                    "professional_title": prof.professional_title,
                    "headline": prof.headline,
                    "is_published": prof.is_published,
                    "user_id": str(prof.user_id),
                }

        # Query actions ordered chronologically
        actions = db.execute(
            select(ModerationAction)
            .where(ModerationAction.case_id == case.id)
            .order_by(ModerationAction.performed_at.asc())
        ).scalars().all()

        action_dtos = [ModerationActionDTO.model_validate(a) for a in actions]
        reviewer_id = actions[-1].moderator_user_id if actions else None

        return ModerationCaseDetailDTO(
            id=case.id,
            case_reference=case.case_reference,
            content_type=case.content_type,
            content_id=case.content_id,
            reason=case.reason,
            reported_by_user_id=case.reported_by_user_id,
            status=case.status,
            current_reviewer_user_id=reviewer_id,
            content_metadata=content_preview,
            actions=action_dtos,
            created_at=case.created_at,
            updated_at=case.updated_at,
        )

    def claim_case(
        self,
        db: Session,
        case_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> ModerationCaseClaimResponseDTO:
        """Claims a moderation case for review, locking it and transitioning to under_review."""
        # Row-level lock to prevent concurrent claim races
        case = db.execute(
            select(ModerationCase).where(ModerationCase.id == case_id).with_for_update()
        ).scalar_one_or_none()
        if not case:
            raise NotFoundError(code="ERR_CASE_NOT_FOUND", message=f"Moderation case {case_id} not found.")

        if case.status in ("approved", "rejected", "removed"):
            raise ConflictError(
                code="ERR_CASE_CLOSED",
                message=f"Cannot claim closed moderation case in status '{case.status}'.",
            )

        prev_status = case.status
        now = datetime.now(timezone.utc)
        case.status = "under_review"
        case.updated_at = now

        # Record administrative claim audit log
        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="claim_moderation_case",
            target_type="moderation_case",
            target_id=str(case.id),
            description=f"Moderator {principal.email} claimed moderation case {case.case_reference}.",
            metadata_json=json.dumps({
                "moderator_user_id": str(principal.id),
                "case_reference": case.case_reference,
                "claimed_at": now.isoformat(),
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ModerationCaseClaimResponseDTO(
            case_id=case.id,
            case_reference=case.case_reference,
            previous_status=prev_status,
            current_status=case.status,
            claimed_by_user_id=principal.id,
            claimed_at=now,
            message=f"Moderation case {case.case_reference} successfully claimed for review.",
        )

    def execute_action(
        self,
        db: Session,
        case_id: UUID,
        payload: ModerationActionCreateRequest,
        principal: AuthenticatedPrincipal,
    ) -> ModerationActionDTO:
        """Executes attributable review decision (approve, reject, unpublish, warn, escalate)."""
        case = db.execute(
            select(ModerationCase).where(ModerationCase.id == case_id).with_for_update()
        ).scalar_one_or_none()
        if not case:
            raise NotFoundError(code="ERR_CASE_NOT_FOUND", message=f"Moderation case {case_id} not found.")

        now = datetime.now(timezone.utc)

        # 1. Insert immutable review action
        action = ModerationAction(
            id=uuid.uuid4(),
            case_id=case.id,
            moderator_user_id=principal.id,
            action_type=payload.action_type,
            reason=payload.reason,
            performed_at=now,
        )
        db.add(action)

        # 2. State machine transitions
        if payload.action_type == "approve":
            case.status = "approved"
            # If programme was previously suspended, reinstate to published
            if case.content_type == "programme":
                prog = db.get(Programme, case.content_id)
                if prog and prog.publication_status == "suspended":
                    prog.publication_status = "published"
                    prog.updated_at = now
            elif case.content_type == "profile":
                prof = db.get(ProfessionalProfile, case.content_id)
                if prof and not prof.is_published:
                    prof.is_published = True
                    prof.updated_at = now

        elif payload.action_type == "reject":
            case.status = "rejected"

        elif payload.action_type == "unpublish":
            case.status = "removed"
            # Non-destructive unpublishing
            if case.content_type == "programme":
                prog = db.get(Programme, case.content_id)
                if prog:
                    prog.publication_status = "suspended"
                    prog.updated_at = now
            elif case.content_type == "profile":
                prof = db.get(ProfessionalProfile, case.content_id)
                if prof:
                    prof.is_published = False
                    prof.updated_at = now

        elif payload.action_type == "warn":
            # Per Doc 04 §2.3: creator warned, content remains published
            case.status = "approved"

        elif payload.action_type == "escalate":
            case.status = "under_review"

        case.updated_at = now

        # 3. Log administrative audit action
        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type=f"moderation_{payload.action_type}",
            target_type="moderation_case",
            target_id=str(case.id),
            description=f"Moderation action '{payload.action_type}' recorded on case {case.case_reference}: {payload.reason}",
            metadata_json=json.dumps({
                "action_type": payload.action_type,
                "content_type": case.content_type,
                "content_id": str(case.content_id),
                "curriculum_remediation_required": payload.curriculum_remediation_required,
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ModerationActionDTO.model_validate(action)

    def get_case_history(self, db: Session, case_id: UUID) -> List[ModerationActionDTO]:
        """Retrieves chronological review action history for a case."""
        case = db.get(ModerationCase, case_id)
        if not case:
            raise NotFoundError(code="ERR_CASE_NOT_FOUND", message=f"Moderation case {case_id} not found.")

        actions = db.execute(
            select(ModerationAction)
            .where(ModerationAction.case_id == case.id)
            .order_by(ModerationAction.performed_at.asc())
        ).scalars().all()
        return [ModerationActionDTO.model_validate(a) for a in actions]

    def list_actions(
        self,
        db: Session,
        page: int = 1,
        page_size: int = 20,
        moderator_user_id: Optional[UUID] = None,
        action_type: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
    ) -> Tuple[List[ModerationActionDTO], int]:
        """Lists system-wide moderation review actions for auditing."""
        stmt = select(ModerationAction)
        if moderator_user_id:
            stmt = stmt.where(ModerationAction.moderator_user_id == moderator_user_id)
        if action_type:
            stmt = stmt.where(ModerationAction.action_type == action_type)
        if from_date:
            stmt = stmt.where(ModerationAction.performed_at >= from_date)
        if to_date:
            stmt = stmt.where(ModerationAction.performed_at <= to_date)

        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        actions = db.execute(
            stmt.order_by(ModerationAction.performed_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).scalars().all()

        return [ModerationActionDTO.model_validate(a) for a in actions], total

    def takedown_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeTakedownRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeTakedownResponseDTO:
        """Executes canonical programme takedown alias (Doc 12 §3.2) preserving curriculum hierarchy."""
        programme = db.execute(
            select(Programme).where(Programme.id == programme_id).with_for_update()
        ).scalar_one_or_none()
        if not programme:
            raise NotFoundError(code="ERR_PROGRAMME_NOT_FOUND", message=f"Programme {programme_id} not found.")

        prev_status = programme.publication_status
        now = datetime.now(timezone.utc)
        programme.publication_status = "suspended"
        programme.updated_at = now

        # Create or update associated ModerationCase
        ref = self._generate_case_reference(db)
        case = ModerationCase(
            id=uuid.uuid4(),
            case_reference=ref,
            content_type="programme",
            content_id=programme.id,
            reason=f"[{payload.reason_category}] {payload.moderator_notes}",
            reported_by_user_id=principal.id,
            status="removed",
            created_at=now,
            updated_at=now,
        )
        db.add(case)
        db.flush()

        action = ModerationAction(
            id=uuid.uuid4(),
            case_id=case.id,
            moderator_user_id=principal.id,
            action_type="unpublish",
            reason=payload.moderator_notes,
            performed_at=now,
        )
        db.add(action)

        modules_cnt = len(programme.modules) if programme.modules else 0
        lessons_cnt = sum(len(m.lessons) for m in programme.modules) if programme.modules else 0

        # Audit log
        audit = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=principal.id,
            action_type="programme_takedown",
            target_type="programme",
            target_id=str(programme.id),
            description=f"Programme takedown executed: {payload.moderator_notes}",
            metadata_json=json.dumps({
                "reason_category": payload.reason_category,
                "modules_preserved": modules_cnt,
                "lessons_preserved": lessons_cnt,
            }),
            performed_at=now,
        )
        db.add(audit)
        db.flush()

        return ProgrammeTakedownResponseDTO(
            programme_id=programme.id,
            previous_status=prev_status,
            current_status=programme.publication_status,
            hierarchy_preserved=True,
            modules_count=modules_cnt,
            lessons_count=lessons_cnt,
            takedown_timestamp=now,
        )


moderation_service = ModerationService()
```

---

### 4.3 Exact FastAPI Route Handlers for `backend/app/modules/administration/router.py`

Mount the following routes in `router.py`:

```python
# =============================================================================
# Milestone M2: Content Moderation & Platform Governance (Features 11 & 12)
# =============================================================================

@router.post(
    "/moderation/cases",
    response_model=StandardResponse[ModerationCaseDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a new content moderation case/flag",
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
def list_moderation_cases(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, pattern="^(pending_review|under_review|approved|rejected|removed)$"),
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
        status=status,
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


# Canonical Specification Alias (Doc 12 §3.2)
@admin_alias_router.post(
    "/moderation/programmes/{programme_id}/takedown",
    response_model=StandardResponse[ProgrammeTakedownResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical alias for programme moderation takedown preserving curriculum hierarchy",
)
def takedown_programme_alias(
    programme_id: UUID,
    payload: ProgrammeTakedownRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer")
    ),
):
    result = moderation_service.takedown_programme(
        db=db,
        programme_id=programme_id,
        payload=payload,
        principal=principal,
    )
    return success_response(data=result)
```

---

## 5. Verification Method

To independently verify this implementation once developed by the M2 worker:

### 5.1 Project Test Command
```powershell
# Run the dedicated F02 moderation test suite
& "database/venv/Scripts/pytest.exe" backend/tests/unit/test_f02_moderation.py -v

# Run the consolidated Wave 8 E2E moderation journeys
& "database/venv/Scripts/pytest.exe" backend/tests/e2e/test_group_f_e2e.py -k "test_f11_f12 or test_f13 or test_tier4_02" -v
```

### 5.2 Specific Assertions to Verify
1. **Least Privilege Route Guard**:
   - Calling `/api/v1/administration/moderation/cases` with role `content_moderator` -> HTTP 200 OK.
   - Calling with role `compliance_officer` -> HTTP 200 OK.
   - Calling with role `platform_admin` -> HTTP 200 OK.
   - Calling with role `support_agent` -> HTTP 403 Forbidden.
   - Calling with role `client` -> HTTP 403 Forbidden.
2. **Claiming State Transition**:
   - `case.status` transitions from `'pending_review'` to `'under_review'`.
   - Attempting to claim a case that is already `'approved'` or `'removed'` -> HTTP 409 Conflict.
3. **Attributable Decisions**:
   - `action_type = 'unpublish'` on a programme:
     - `case.status` transitions to `'removed'`.
     - `programme.publication_status` transitions to `'suspended'`.
     - `assert len(programme.modules) == 1` and `assert len(programme.modules[0].lessons) == 1` (zero child deletions).
   - `action_type = 'unpublish'` on a professional profile:
     - `profile.is_published` becomes `False`.
     - `user.account_status` strictly remains `'active'`.
   - `action_type = 'approve'`:
     - If previously suspended, restored to `'published'` and profile `is_published = True`.
4. **Invalidation Conditions**:
   - Hard-deleting `modules` or `lessons` upon programme moderation takedown.
   - Deactivating or suspending a user's account (`users.account_status = 'suspended'`) upon moderating their profile.
   - Allowing `support_agent` or unauthorized callers to claim moderation cases or take actions.
   - Attempting to insert an invalid `action_type` (e.g. `'claim'`) into `moderation_actions` violating `ck_mod_action_type`.
