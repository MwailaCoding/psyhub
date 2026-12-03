# Milestone M2 Feature 13: Non-Destructive Programme Suspension Investigation Report

- **Document Reference**: `handoff.md`
- **Workstream**: Wave 8 Administration and Operations (Group F)
- **Feature**: Feature 13 (Non-Destructive Programme Suspension & Curriculum Preservation)
- **Author**: Explorer Agent `explorer_m2_2`
- **Target Audience**: Orchestrator `orchestrator_group_f_gen2`, M2 Worker (`F_WORKER_M2`), QA Lead (`G00` / `F07`)
- **Status**: Complete & Verified

---

## 1. Observation

Direct observations from inspection of the repository source code, database package, runtime modules, test suites, and governing specification documents:

### 1.1 Database Package Model Definitions (`psychhub_db.models.marketplace`)
In `database/src/psychhub_db/models/marketplace/__init__.py`:
- **`Programme`** (lines 31–56):
  - Table name: `programmes`.
  - Primary key: `id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)`.
  - Unique Public Slug: `slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)`.
  - Publication Status: `publication_status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)`.
  - Publication Status Check Constraint: `CheckConstraint("publication_status IN ('draft', 'published', 'archived', 'suspended')", name="ck_programme_pub_status")`.
  - Relationship to Modules: `modules: Mapped[List["Module"]] = relationship("Module", back_populates="programme", order_by="Module.display_order")`.
- **`Module`** (lines 58–76, represents curriculum modules / "ProgrammeModule"):
  - Table name: `modules`.
  - Primary key: `id: Mapped[uuid.UUID]`.
  - Foreign key: `programme_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("programmes.id", ondelete="CASCADE"), nullable=False)`.
  - Display order: `display_order: Mapped[int] = mapped_column(Integer, nullable=False)`.
  - Unique Constraint: `UniqueConstraint("programme_id", "display_order", name="uq_module_programme_order")`.
  - Relationship to Lessons: `lessons: Mapped[List["Lesson"]] = relationship("Lesson", back_populates="module", order_by="Lesson.display_order")`.
- **`Lesson`** (lines 78–100, represents curriculum lessons / "ModuleLesson"):
  - Table name: `lessons`.
  - Primary key: `id: Mapped[uuid.UUID]`.
  - Foreign key: `module_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("modules.id", ondelete="CASCADE"), nullable=False)`.
  - Slug: `slug: Mapped[str] = mapped_column(String(255), nullable=False)`.
  - Display order: `display_order: Mapped[int] = mapped_column(Integer, nullable=False)`.
  - Body Content & Media: `body_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)`, `media_storage_ref: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)`.
  - Unique Constraint: `UniqueConstraint("module_id", "display_order", name="uq_lesson_module_order")`.
- **`PublicationHistory`** (lines 139–150):
  - Table name: `publication_history`.
  - Records status transitions: `programme_id`, `old_status`, `new_status`, `reason`, `changed_by_user_id`, `changed_at`.
- **`Enrolment`** (lines 151–162):
  - Table name: `enrolments`.
  - Status: `status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)`.

### 1.2 Administrative Moderation Models (`psychhub_db.models.administration`)
In `database/src/psychhub_db/models/administration/__init__.py`:
- **`ModerationCase`** (lines 412–459):
  - Table name: `moderation_cases`.
  - Check constraint: `content_type IN ('programme', 'lesson', 'resource', 'profile')`.
  - Check constraint: `status IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')`.
  - Indexes: `ix_mod_cases_content` (`content_type`, `content_id`), `ix_mod_cases_status` (`status`).
- **`ModerationAction`** (lines 461–495):
  - Table name: `moderation_actions`.
  - Case linkage: `case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("moderation_cases.id", ondelete="CASCADE"), nullable=False)`.
  - Moderator identity: `moderator_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`.
  - Action type constraint: `CheckConstraint("action_type IN ('approve', 'reject', 'unpublish', 'warn', 'escalate')", name="ck_mod_action_type")`.
- **`AdministrativeAction`** (lines 744–772):
  - Table name: `administrative_actions`.
  - Immutable audit trail fields: `admin_user_id`, `action_type`, `target_type`, `target_id`, `description`, `metadata_json`, `performed_at`.

### 1.3 Authoritative Specification Directives (`docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`)
- **Section 2.3 (Content Moderation State Transition Matrix)**:
  - Trigger `unpublish`: Target content impact: `programmes.publication_status = 'suspended'`. Removed from marketplace directory. `publication_history` logged; **curriculum hierarchy completely preserved**. Case status becomes `'removed'`.
  - Trigger `reinstate`: Target content impact: `programmes.publication_status = 'published'`. Restored to marketplace directory. Case status becomes `'approved'`.
- **Section 2.4 (Curriculum Hierarchy Preservation on Moderation Takedown)**:
  - Invariant: `Marketplace Suspension == Visibility Demotion (NOT Data Erasure)`.
  - Rules:
    1. Public catalog exclusion: `publication_status` becomes `'suspended'`, slug hidden from search and new checkouts.
    2. Curriculum integrity: Child `modules` records remain intact with exact `display_order`. Child `lessons` remain intact with exact `display_order`, `body_content`, and media storage references.
    3. Learner continuity: Students previously enrolled maintain read access to completed lessons and syllabus.
- **Section 4.2 (Invalidation Conditions)**:
  - "Hard-deleting `programme_modules`, `module_lessons`, or `lesson_resources` from the database upon moderation takedown."

### 1.4 Existing Marketplace Runtime Behavior (`backend/app/modules/marketplace/`)
- In `backend/app/modules/marketplace/enrolment_service.py`:
  - Line 102 (`list_catalog_programmes`): Filters strictly by `Programme.publication_status == "published"`. Suspended programmes are completely excluded from public search and catalog listings.
  - Line 192 (`get_catalog_programme_by_slug`): `if programme.publication_status != "published": raise ResourceNotFoundError("Programme", slug_or_id)` -> Returns HTTP 404 for public callers accessing the slug.
  - Line 277 (`get_preview_lesson_by_slug`): Free preview access is denied if `programme.publication_status != "published"`.
  - Lines 339–340 & 397–400 (`check_programme_entitlement`):
    ```python
    # Active or completed enrolment -> True (even if programme was later archived/suspended)
    for enr in enrolments:
        if enr.status in ("active", "completed"):
            return EntitlementCheckResponse(has_access=True, is_entitled=True, ...)
    ```
    Confirms enrolled learners retain uninterrupted access even when `publication_status == 'suspended'`.
  - Lines 519 & 626: Direct enrolment and purchase checkouts reject non-published programmes with HTTP 400 (`"Cannot enrol in a programme with status 'suspended'"`).
- In `backend/app/modules/marketplace/author_service.py`:
  - Line 252: `if programme.publication_status == "suspended": raise StateTransitionError("Suspended programmes cannot be edited while under moderation freeze.")`.
  - Lines 1169, 1231, 1282: Author cannot publish, unpublish, or archive a suspended programme.
  - Lines 1315–1368 (`handle_moderation_action`): Implements internal moderation handler transitioning `publication_status` between `"suspended"` and `"published"`, logging to `PublicationHistory`.

### 1.5 Existing Administrative Module Foundation (`backend/app/modules/administration/`)
- In `backend/app/modules/administration/service.py` (lines 163–186):
  `administration_service.record_administrative_action` writes an immutable record to `administrative_actions` table with JSON metadata and actor user ID.
- In `backend/app/modules/administration/router.py` (lines 54–71):
  `require_admin_roles(*allowed_roles)` enforces least-privilege role guards rejecting monolithic `super_admin` bypasses.

---

## 2. Logic Chain

From the observed facts to the architecture and implementation design:

1. **Model Representation (Observation 1.1)**:
   The SQLAlchemy models in `psychhub_db.models.marketplace` are named `Programme` (table `programmes`), `Module` (table `modules`), and `Lesson` (table `lessons`). They link via foreign keys with `ondelete="CASCADE"`. Therefore, deleting a `Programme` would cascade and destroy all child modules and lessons. Non-destructive suspension must NEVER call `db.delete(programme)` or `db.delete(module)`.

2. **Database Invariant (Observations 1.1, 1.3, 1.4)**:
   The column `programmes.publication_status` has a CheckConstraint permitting `'draft'`, `'published'`, `'archived'`, and `'suspended'`. Suspending a programme means setting `publication_status = 'suspended'`. This avoids any schema changes or table drops.

3. **Public Hiding & Slug Unindexing (Observation 1.4)**:
   Because `list_catalog_programmes` queries `Programme.publication_status == "published"` and `get_catalog_programme_by_slug` raises `ResourceNotFoundError` for any programme not in `"published"` state, mutating `publication_status` to `"suspended"` immediately and automatically renders the programme unindexed and inaccessible via public slug endpoints without modifying marketplace code.

4. **Curriculum Hierarchy Preservation (Observations 1.1, 1.3)**:
   `Programme.modules` and `Module.lessons` are ordered by `display_order`. Setting `publication_status = 'suspended'` leaves `modules` and `lessons` rows untouched in the database, preserving all text content, media references, durations, resource attachments, and exact `display_order` sequence.

5. **Learner Continuity Invariant (Observation 1.4)**:
   `MarketplaceEnrolmentService.check_programme_entitlement` evaluates active and completed enrolments in `enrolments` independent of `programmes.publication_status`. Therefore, existing enrolled students maintain read access to syllabus lessons, lesson progress tracking (`lesson_progress`), and completion certificates. New student checkouts are blocked by `enrolment_service.py:626`.

6. **Administrative Service & Endpoint Mapping (Observations 1.2, 1.3, 1.5)**:
   Group F owns the administrative governance control plane.
   Per the Disjoint File Ownership Matrix in `PROJECT.md`, Milestone M2 implements `backend/app/modules/administration/moderation_service.py` and unit tests in `backend/tests/unit/test_f02_moderation.py`.
   The endpoints must be:
   - Primary: `POST /api/v1/administration/moderation/programmes/{programme_id}/suspend`
   - Primary: `POST /api/v1/administration/moderation/programmes/{programme_id}/reinstate`
   - Canonical aliases: `POST /api/v1/admin/moderation/programmes/{programme_id}/suspend`
   - Canonical aliases: `POST /api/v1/admin/moderation/programmes/{programme_id}/takedown` (alias to suspend per Doc 12 §3.2)
   - Canonical aliases: `POST /api/v1/admin/moderation/programmes/{programme_id}/reinstate`
   Authorized roles: `content_moderator` and `compliance_officer` (per Doc 14 Authorization Matrix).

7. **Audit Logging (Observations 1.2, 1.5)**:
   Every suspension and reinstatement must generate:
   - A `PublicationHistory` record for the marketplace domain.
   - An `AdministrativeAction` record in the administration domain via `administration_service.record_administrative_action` containing structured metadata (`programme_slug`, `previous_status`, `new_status`, `modules_count`, `lessons_count`, `reason_category`, `case_id`).
   - If linked to a `ModerationCase`, update `case.status` (`"removed"` on suspend, `"approved"` on reinstate) and append a `ModerationAction` (`action_type = "unpublish"` or `"approve"`).

---

## 3. Caveats

1. **Cross-Group Database Write Boundary**:
   Group F updates `programmes.publication_status` and inserts into `publication_history` in the shared database schema (`psychhub_db`), but must not modify Group C source code (`backend/app/modules/marketplace/`). Group C already provides `MarketplaceAuthorService.handle_moderation_action`, but Group F's dedicated `moderation_service.py` should execute the transaction directly in the admin module context to guarantee atomic updates with `administrative_actions`, `moderation_cases`, and `moderation_actions`.
2. **Model Class Naming Convention**:
   The specifications occasionally refer to `"ProgrammeModule"` and `"ModuleLesson"`. The actual SQLAlchemy ORM classes in `psychhub_db.models.marketplace` are named `Module` and `Lesson`, mapped to tables `modules` and `lessons`. Implementations and test assertions must import and query `Programme`, `Module`, and `Lesson`.
3. **Database Check Constraint Values**:
   The database check constraint `ck_programme_pub_status` accepts `'suspended'`. While informal text in Doc 16 §2.2 mentioned `moderation_suspended`, the authoritative schema check constraint in `031e6e8c762e_initial_schema.py` and `psychhub_db.models.marketplace` strictly accepts `'suspended'`. Using `'moderation_suspended'` would fail with `CheckConstraint` violation.

---

## 4. Conclusion & Implementation Recommendations

Feature 13 (Non-Destructive Programme Suspension) must be implemented by M2 Worker as follows:

### 4.1 Required Schemas (`backend/app/modules/administration/schemas.py`)
Add the following request/response DTOs:

```python
class ProgrammeSuspensionRequest(BaseModel):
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
    reason: str = Field(..., min_length=10, max_length=2000, description="Reinstatement rationale")
    case_id: Optional[UUID] = Field(default=None, description="Linked ModerationCase UUID")
    verification_notes: Optional[str] = Field(default=None, max_length=2000)


class ProgrammeModerationResponseDTO(BaseModel):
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
```

### 4.2 Moderation Service Implementation (`backend/app/modules/administration/moderation_service.py`)
M2 Worker must implement `ModerationService` with:

```python
class ModerationService:
    def suspend_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeSuspensionRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeModerationResponseDTO:
        # 1. Lookup programme
        programme = db.get(Programme, programme_id)
        if not programme:
            raise NotFoundError(code="PROGRAMME_NOT_FOUND", message=f"Programme '{programme_id}' not found.")

        # 2. Check state transition
        if programme.publication_status == "suspended":
            raise ConflictError(
                code="ERR_PROGRAMME_ALREADY_SUSPENDED",
                message=f"Programme '{programme.title}' is already suspended under moderation freeze.",
            )

        old_status = programme.publication_status
        now = datetime.now(timezone.utc)

        # 3. Snapshot child hierarchy to guarantee zero data erasure
        modules_count = len(programme.modules)
        lessons_count = sum(len(m.lessons) for m in programme.modules)

        # 4. Mutate publication status to 'suspended'
        programme.publication_status = "suspended"
        programme.updated_at = now

        # 5. Insert PublicationHistory
        pub_hist = PublicationHistory(
            programme_id=programme.id,
            old_status=old_status,
            new_status="suspended",
            reason=f"[MODERATION:SUSPEND] {payload.reason}",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_hist)

        # 6. Update linked ModerationCase and insert ModerationAction if case_id provided
        if payload.case_id:
            mod_case = db.get(ModerationCase, payload.case_id)
            if mod_case:
                mod_case.status = "removed"
                mod_case.updated_at = now
                action = ModerationAction(
                    case_id=mod_case.id,
                    moderator_user_id=principal.id,
                    action_type="unpublish",
                    reason=payload.reason,
                    performed_at=now,
                )
                db.add(action)

        # 7. Record immutable AdministrativeAction audit log
        admin_action = administration_service.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="programme_suspension",
            target_type="programme",
            target_id=str(programme.id),
            description=payload.reason,
            metadata={
                "programme_slug": programme.slug,
                "previous_status": old_status,
                "new_status": "suspended",
                "modules_count": modules_count,
                "lessons_count": lessons_count,
                "reason_category": payload.reason_category,
                "case_id": str(payload.case_id) if payload.case_id else None,
            },
        )
        db.flush()

        return ProgrammeModerationResponseDTO(
            programme_id=programme.id,
            slug=programme.slug,
            previous_status=old_status,
            current_status="suspended",
            hierarchy_preserved=True,
            modules_count=modules_count,
            lessons_count=lessons_count,
            action_timestamp=now,
            moderator_user_id=principal.id,
            case_id=payload.case_id,
            administrative_action_id=admin_action.id,
            message="Programme successfully suspended; curriculum hierarchy completely preserved.",
        )

    def reinstate_programme(
        self,
        db: Session,
        programme_id: UUID,
        payload: ProgrammeReinstatementRequest,
        principal: AuthenticatedPrincipal,
    ) -> ProgrammeModerationResponseDTO:
        programme = db.get(Programme, programme_id)
        if not programme:
            raise NotFoundError(code="PROGRAMME_NOT_FOUND", message=f"Programme '{programme_id}' not found.")

        if programme.publication_status != "suspended":
            raise PsychHubAPIException(
                status_code=400,
                code="ERR_INVALID_STATUS_TRANSITION",
                message=f"Only suspended programmes can be reinstated. Current status is '{programme.publication_status}'.",
            )

        now = datetime.now(timezone.utc)
        modules_count = len(programme.modules)
        lessons_count = sum(len(m.lessons) for m in programme.modules)

        programme.publication_status = "published"
        programme.updated_at = now

        pub_hist = PublicationHistory(
            programme_id=programme.id,
            old_status="suspended",
            new_status="published",
            reason=f"[MODERATION:REINSTATE] {payload.reason}",
            changed_by_user_id=principal.id,
            changed_at=now,
        )
        db.add(pub_hist)

        if payload.case_id:
            mod_case = db.get(ModerationCase, payload.case_id)
            if mod_case:
                mod_case.status = "approved"
                mod_case.updated_at = now
                action = ModerationAction(
                    case_id=mod_case.id,
                    moderator_user_id=principal.id,
                    action_type="approve",
                    reason=payload.reason,
                    performed_at=now,
                )
                db.add(action)

        admin_action = administration_service.record_administrative_action(
            db=db,
            admin_user_id=principal.id,
            action_type="programme_reinstatement",
            target_type="programme",
            target_id=str(programme.id),
            description=payload.reason,
            metadata={
                "programme_slug": programme.slug,
                "previous_status": "suspended",
                "new_status": "published",
                "modules_count": modules_count,
                "lessons_count": lessons_count,
                "case_id": str(payload.case_id) if payload.case_id else None,
            },
        )
        db.flush()

        return ProgrammeModerationResponseDTO(
            programme_id=programme.id,
            slug=programme.slug,
            previous_status="suspended",
            current_status="published",
            hierarchy_preserved=True,
            modules_count=modules_count,
            lessons_count=lessons_count,
            action_timestamp=now,
            moderator_user_id=principal.id,
            case_id=payload.case_id,
            administrative_action_id=admin_action.id,
            message="Programme successfully reinstated to general catalog.",
        )
```

### 4.3 Route Handlers (`backend/app/modules/administration/router.py`)
Mount on `router` and `admin_alias_router`:

```python
@router.post(
    "/moderation/programmes/{programme_id}/suspend",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Non-destructively suspend programme publication and delist from catalog",
)
def suspend_programme(
    programme_id: UUID,
    payload: ProgrammeSuspensionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer")
    ),
):
    result = moderation_service.suspend_programme(db=db, programme_id=programme_id, payload=payload, principal=principal)
    return success_response(data=result)


@admin_alias_router.post(
    "/moderation/programmes/{programme_id}/takedown",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Canonical takedown alias for programme suspension",
)
def takedown_programme_alias(
    programme_id: UUID,
    payload: ProgrammeSuspensionRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer")
    ),
):
    return suspend_programme(programme_id=programme_id, payload=payload, db=db, principal=principal)


@router.post(
    "/moderation/programmes/{programme_id}/reinstate",
    response_model=StandardResponse[ProgrammeModerationResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Reinstate suspended programme back to published status",
)
def reinstate_programme(
    programme_id: UUID,
    payload: ProgrammeReinstatementRequest,
    db: Session = Depends(get_db),
    principal: AuthenticatedPrincipal = Depends(
        require_admin_roles("content_moderator", "compliance_officer")
    ),
):
    result = moderation_service.reinstate_programme(db=db, programme_id=programme_id, payload=payload, principal=principal)
    return success_response(data=result)
```

### 4.4 Test Assertions Required for `test_f02_moderation.py`
In `backend/tests/unit/test_f02_moderation.py`, M2 Worker must implement:

```python
class TestF13NonDestructiveProgrammeSuspension:
    """Rigorous verification of Feature 13: Zero Data Erasure Invariant."""

    def test_programme_suspension_preserves_modules_lessons_and_orders(
        self, client: TestClient, db_session: Session
    ):
        # 1. Setup instructor, multi-module programme, multiple lessons with exact display_order
        ...
        pre_module_count = len(programme.modules)  # e.g., 2
        pre_lesson_counts = [len(m.lessons) for m in programme.modules]  # e.g., [2, 1]
        pre_module_orders = [m.display_order for m in programme.modules]  # [1, 2]
        pre_lesson_orders = [[l.display_order for l in m.lessons] for m in programme.modules]
        pre_lesson_bodies = [[l.body_content for l in m.lessons] for m in programme.modules]

        # 2. Execute suspension via endpoint as content_moderator
        res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/suspend",
            headers=moderator_headers,
            json={"reason": "Contains unsubstantiated neuro-enhancement claims requiring review."},
        )
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["current_status"] == "suspended"
        assert data["hierarchy_preserved"] is True
        assert data["modules_count"] == pre_module_count

        # 3. Direct DB Invariant Verification (Zero Data Erasure)
        reloaded = db_session.get(Programme, programme.id)
        assert reloaded.publication_status == "suspended"
        assert len(reloaded.modules) == pre_module_count, "Modules count must be identical!"
        assert [m.display_order for m in reloaded.modules] == pre_module_orders, "Module display_order preserved!"
        for idx, mod in enumerate(reloaded.modules):
            assert len(mod.lessons) == pre_lesson_counts[idx], f"Lessons count for module {idx} intact!"
            assert [l.display_order for l in mod.lessons] == pre_lesson_orders[idx], "Lesson display_order preserved!"
            assert [l.body_content for l in mod.lessons] == pre_lesson_bodies[idx], "Lesson body content preserved!"

        # 4. Public Unindexing Assertion (Slug hidden from public)
        pub_res = client.get(f"/api/v1/programmes/{programme.slug}")
        assert pub_res.status_code == 404, "Suspended programme must return 404 to public callers!"

        cat_res = client.get("/api/v1/programmes")
        cat_slugs = [p["slug"] for p in cat_res.json().get("items", [])]
        assert programme.slug not in cat_slugs, "Suspended programme must be omitted from public catalog!"

        # 5. Enrolled Learner Continuity Assertion
        learner_view = client.get(
            f"/api/v1/learner/programmes/{programme.slug}/lessons/{enrolled_lesson.slug}",
            headers=learner_headers,
        )
        assert learner_view.status_code == 200, "Enrolled learner must maintain continuous read access!"

        # 6. Audit Trail Assertion
        pub_log = (
            db_session.query(PublicationHistory)
            .filter_by(programme_id=programme.id)
            .order_by(PublicationHistory.changed_at.desc())
            .first()
        )
        assert pub_log.old_status == "published"
        assert pub_log.new_status == "suspended"
        assert pub_log.changed_by_user_id == moderator_user.id

        admin_act = (
            db_session.query(AdministrativeAction)
            .filter_by(target_type="programme", target_id=str(programme.id))
            .first()
        )
        assert admin_act.action_type == "programme_suspension"
        assert admin_act.admin_user_id == moderator_user.id
        meta = json.loads(admin_act.metadata_json)
        assert meta["new_status"] == "suspended"
        assert meta["modules_count"] == pre_module_count

        # 7. Reinstatement Assertion
        reinstate_res = client.post(
            f"/api/v1/administration/moderation/programmes/{programme.id}/reinstate",
            headers=moderator_headers,
            json={"reason": "Creator removed unsupported claims; verified by clinical reviewer."},
        )
        assert reinstate_res.status_code == 200
        assert db_session.get(Programme, programme.id).publication_status == "published"
        assert client.get(f"/api/v1/programmes/{programme.slug}").status_code == 200

    def test_unauthorized_roles_denied_suspension(self, client: TestClient, db_session: Session):
        # Support agent or regular client attempting suspension receives 403 Forbidden
        for role in ["support_agent", "client", "credential_verifier"]:
            _, _, headers = _create_test_user(client, db_session, role, [role])
            res = client.post(
                f"/api/v1/administration/moderation/programmes/{uuid.uuid4()}/suspend",
                headers=headers,
                json={"reason": "Unauthorized attempt."},
            )
            assert res.status_code == 403
```

---

## 5. Verification Method

To independently verify this investigation and validate the subsequent M2 implementation:

### 5.1 Project Test Command
Execute the comprehensive test suites verifying curriculum hierarchy preservation and Group F E2E workflows:

```powershell
# 1. Run existing Phase 5 baseline programme hierarchy test
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" database/tests/e2e/test_workflow_03_programme_hierarchy.py -v

# 2. Run Group F E2E test suite (verifying Tier 1 F13, Tier 3 curriculum preservation, Tier 4 moderation lifecycle)
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/e2e/test_group_f_e2e.py -k "programme" -v

# 3. Run Group C comprehensive test suite (verifying catalog delisting and learner continuity)
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/marketplace/test_group_c_comprehensive.py -k "test_c04" -v

# 4. Once M2 Worker implements test_f02_moderation.py, execute:
& "c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe" backend/tests/unit/test_f02_moderation.py -v
```

### 5.2 Files to Inspect
1. `database/src/psychhub_db/models/marketplace/__init__.py`: Lines 31–100 (`Programme`, `Module`, `Lesson`, `ck_programme_pub_status`).
2. `database/src/psychhub_db/models/administration/__init__.py`: Lines 412–495 (`ModerationCase`, `ModerationAction`, `AdministrativeAction`).
3. `backend/app/modules/marketplace/enrolment_service.py`: Lines 102, 192, 339–340, 397–400 (Public slug hiding and learner continuity).
4. `backend/app/modules/marketplace/author_service.py`: Lines 252, 1315–1368 (Author suspension freeze and moderation action handler).
5. `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`: Sections 2.3, 2.4, 3, 4.2.

### 5.3 Invalidation Conditions
The implementation shall be invalidated if any of the following occur:
1. Deleting rows from `modules`, `lessons`, or `resource_attachments` upon moderation suspension.
2. Modifying `display_order` or stripping lesson body/media content during suspension.
3. Permitting non-moderator roles (e.g. `support_agent`, `platform_admin` wildcard bypass, or `client`) to call `/moderation/programmes/{id}/suspend`.
4. Using an unapproved publication status literal (e.g. `'removed'` or `'moderation_suspended'`) that violates `ck_programme_pub_status`.
5. Revoking course access from previously enrolled learners who hold active enrolments.
6. Failing to insert corresponding audit records in `administrative_actions` and `publication_history`.
