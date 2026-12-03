# Technical Investigation Handoff: Complaints Intake, Investigation Lifecycle & Disciplinary Sanctions (Features 19 & 20)

**Document Reference**: `.agents/teamwork/explorer_m3_2/handoff.md`  
**Author**: `explorer_m3_2` (Teamwork Explorer)  
**Date**: 2026-11-12T10:20:00Z  
**Parent Agent**: `orchestrator_group_f_gen4` (`f8d17b95-e523-4124-aaaf-28f3dadb4ffe`)  
**Mission**: Milestone M3 Technical Investigation for Formal Complaints Intake, Investigation Lifecycle, Disciplinary Sanctions, and Refund Recommendations (Features 19–20) ensuring APP-01 and APP-02 compliance.

---

## 1. Observation

### 1.1 Existing Database Models & Migrations
Direct inspection of database models and Alembic migrations revealed:
- **`database/src/psychhub_db/models/administration/__init__.py`** (Lines 327–405):
  - `class Complaint(Base)`:
    - Primary key: `id: Mapped[uuid.UUID]`
    - Unique reference: `complaint_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)`
    - Foreign keys: `complainant_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)` and `respondent_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`
    - Attributes: `complaint_category: Mapped[str] = mapped_column(String(64), nullable=False)`, `description: Mapped[str] = mapped_column(Text, nullable=False)`, `status: Mapped[str] = mapped_column(String(32), default="submitted", nullable=False)`, `resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)`, `created_at`, `updated_at`, `resolved_at`
    - Relationships: `reviews: Mapped[list["ComplaintReview"]] = relationship("ComplaintReview", back_populates="complaint")`
    - Constraints:
      - `CheckConstraint("status IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')", name="ck_complaint_status")` (Line 370)
      - Indexes: `Index("ix_complaints_respondent", "respondent_user_id")`, `Index("ix_complaints_status", "status")`
  - `class ComplaintReview(Base)`:
    - Primary key: `id: Mapped[uuid.UUID]`
    - Foreign keys: `complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False)` and `reviewer_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`
    - Attributes: `action_taken: Mapped[str] = mapped_column(String(64), nullable=False)`, `notes: Mapped[str] = mapped_column(Text, nullable=False)`, `reviewed_at: Mapped[datetime]`
    - Relationships: `complaint: Mapped["Complaint"] = relationship("Complaint", back_populates="reviews")`
- **`database/alembic/versions/031e6e8c762e_initial_schema.py`** (Lines 273–292, 679–688):
  - Confirms tables `complaints` and `complaint_reviews` are part of the baseline schema migration.
  - The check constraint `ck_complaints_ck_complaint_status` explicitly mandates:
    `status IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')`.
  - Notice: No `complaint_evidence` or `complaint_attachments` table exists in the database.
  - No database-level check constraint or enum restricts `complaint_category` (it is a standard `String(64)` column).

### 1.2 Existing Backend Implementation
Inspection of `backend/app/modules/administration/`:
- **`schemas.py`** (Lines 453–466):
  - `RefundRecommendedSignal` is already implemented:
    ```python
    class RefundRecommendedSignal(BaseModel):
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
    ```
- **`moderation_service.py`** (Lines 840–920, 970–1028):
  - Method `suspend_professional_practice(db, profile_id, admin_user_id, reason, disciplinary_reference=None)`:
    - Sets `profile.is_published = False`.
    - Sets `auth.authorization_status = "suspended"`.
    - Enforces decoupling invariant: `user.account_status` strictly remains `'active'` (learner enrolments and personal therapy client bookings preserved).
    - Logs `AdministrativeAction(action_type="professional_practice_suspended")` recording `disciplinary_reference`.
  - Method `emit_refund_recommendation_signal(...)` demonstrates emitting `RefundRecommendedSignal` and logging an `AdministrativeAction` without touching ledger tables.
- **`router.py`** and **`service.py`**:
  - Currently contain M1 staff RBAC, settings, announcements, and M2 moderation services.
  - Complaints routes (`/api/v1/admin/complaints` and `/api/v1/administration/complaints`) and complaints business methods are currently uninstantiated.

### 1.3 Existing E2E Test Expectations
- **`backend/tests/e2e/test_group_f_e2e.py`**:
  - Lines 658–693 (`test_f19_f20_complaints_intake_and_remedies`):
    - Tests intake of `Complaint` with `complainant` (role `client`), `respondent` (role `professional`), and `officer` (role `complaints_officer`).
    - Creates `ComplaintReview` with `action_taken="formal_warning_issued"` and notes mentioning `"refund signal to Group E"`.
    - Transitions `complaint.status = "resolved"`.
  - Lines 1499–1533 (`test_tier3_06_complaint_remedy_refund_signal_financial_boundary`):
    - Creates `Complaint` with status `"under_review"`.
    - Reviews with `action_taken="refund_recommended_signal"`.
    - Transitions `complaint.status = "resolved"`.
- Test runner execution verification:
  `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/unit/test_f01_admin_rbac.py -q`
  Result: 34 passed, 0 failed in 24.02s.

---

## 2. Logic Chain

1. **Database Schema & Check Constraint Compatibility**:
   - *Observation*: The DB check constraint `ck_complaint_status` restricts `status` to `('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')`.
   - *Observation*: DISPATCH.md specifies the lifecycle as: `submitted`, `under_investigation`, `action_proposed`, `resolved`, `dismissed`.
   - *Reasoning*: If an application inserts `'under_investigation'` or `'action_proposed'` directly into the database without mapping, PostgreSQL/SQLite will reject the transaction with an `IntegrityError` (CheckConstraint violation).
   - *Deduction*: Wave 1 repository rules prohibit changing Alembic migrations or altering database schemas. Therefore, the service and API layer must map or alias:
     - `under_investigation` <-> `under_review`
     - `action_proposed` <-> `escalated`
     This satisfies both the dispatch requirement and existing database integrity.

2. **Evidence Attachments Handling**:
   - *Observation*: There is no `complaint_evidence` table in `psychhub_db`, whereas `safeguarding_evidence` exists specifically for safeguarding cases.
   - *Reasoning*: The dispatch requires intake schemas to accept evidence attachments (`evidence_attachments`).
   - *Deduction*: The Pydantic schema `ComplaintCreateRequest` should accept `evidence_attachments: Optional[List[str]] = Field(default_factory=list)`. When storing to the database, since `Complaint` has no column for attachments, the service should append/format evidence URLs into `description` (e.g. `\n\nEvidence Attachments:\n- <url>`) and/or persist them into the `AdministrativeAction` audit metadata. This guarantees zero schema mutations while preserving attachment references.

3. **Collision-Resistant Reference Generation**:
   - *Observation*: The required reference format is `CMP-YYYYMMDD-XXXXXX` (e.g., `CMP-20261112-9F4A82`).
   - *Observation*: The column `complaint_reference` is `String(32)` unique. `CMP-YYYYMMDD-XXXXXX` is 19 characters, well within 32 chars.
   - *Deduction*: A generator utilizing `secrets.token_hex(3).upper()` (6 hexadecimal characters) prefixed by `CMP-YYYYMMDD-` produces collision-resistant references.

4. **RBAC & Duty Separation**:
   - *Observation*: Specification Doc 14 (Authorization Matrix) and DISPATCH.md assign complaint investigation and sanctions exclusively to `complaints_officer` and `compliance_officer`.
   - *Observation*: Complainants and respondents must be prevented from self-investigating (`principal.id != complaint.complainant_user_id` and `principal.id != complaint.respondent_user_id`).
   - *Deduction*: Endpoints modifying complaint status, recording reviews, or issuing disciplinary remedies must enforce `require_admin_roles("complaints_officer", "compliance_officer")` and validate against conflicts of interest.

5. **APP-01 Compliance (Clinical Boundary & Relationship Trigger)**:
   - *Observation*: APP-01 gate mandates that administrative, moderation, and disciplinary actions never automatically create clinician verifications or therapist-client relationships.
   - *Reasoning*: When a practitioner is subject to disciplinary action or subsequent reinstatement, no record in `engagements`, `bookings`, or `therapist_client_relationships` may be created.
   - *Deduction*: Practice suspension referrals route to `compliance_officer` and reuse the decoupled practice suspension logic (`profile.is_published = False`, `authorization_status = "suspended"`, `user.account_status = "active"`). Reinstatement requires explicit clearance verification without automatic relationship synthesis.

6. **APP-02 Compliance (Financial Ledger Boundary & Refund Recommendations)**:
   - *Observation*: APP-02 gate and Group F boundaries prohibit administrative modules from directly modifying `financial_ledgers`, `payments`, or ledger journal entries.
   - *Observation*: `RefundRecommendedSignal` is already modeled in `schemas.py` and implemented in `moderation_service.py`.
   - *Deduction*: When resolving a complaint with a refund remedy, the service emits `RefundRecommendedSignal` containing `complaint_id`, `client_user_id`, `amount`, and `currency`, and records an immutable `AdministrativeAction`. It strictly delegates ledger execution to Group E.

---

## 3. Caveats

1. **State Machine Terminology Alignment**:
   - DB check constraint uses `under_review` and `escalated`, while dispatch refers to `under_investigation` and `action_proposed`. The implementation must support both transparently to avoid breaking existing E2E tests (`test_f19_f20_complaints_intake_and_remedies` uses `under_review`).
2. **Safeguarding Boundary Invariant**:
   - If a complaint category is `safeguarding_concern` or the narrative discloses suicidal ideation, child abuse, or imminent harm, the complaints officer must execute a blind escalation into Safeguarding (`/api/v1/support/tickets/{id}/escalate-safeguarding` or equivalent safeguarding intake), air-gapping the complaint from ordinary staff.
3. **No Direct Ledger Alterations**:
   - Under no circumstances should the complaints worker attempt to import or mutate `financial_ledgers` or `payment_transactions`. Group E holds exclusive payment authority.

---

## 4. Conclusion & Technical Recommendations

### 4.1 Schema Definitions for `backend/app/modules/administration/schemas.py`

The M3 implementation worker should append the following Pydantic schemas:

```python
# =============================================================================
# Milestone M3: Features 19 & 20 Formal Complaints & Disciplinary Sanctions
# =============================================================================

class ComplaintCreateRequest(BaseModel):
    """Payload for lodging a formal complaint against a participant."""
    respondent_user_id: UUID = Field(
        ..., description="UUID of user or professional accused of misconduct."
    )
    complaint_category: Literal[
        "clinical_misconduct",
        "unprofessional_behavior",
        "billing_dispute",
        "platform_violation",
        "safeguarding_concern",
        "ethics_violation",
        "unprofessional_conduct",
        "financial_dispute",
        "harassment",
        "boundary_violation",
        "session_abandonment",
    ] = Field(
        ..., description="Canonical complaint category."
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
    action_taken: Literal[
        "warning_letter",
        "practice_suspension_referral",
        "platform_ban_referral",
        "refund_recommendation",
        "investigation_note",
        "dismissal_finding",
        "board_referral",
        "formal_warning_issued",
        "refund_recommended_signal",
    ] = Field(
        ..., description="Action verb or disciplinary sanction type."
    )
    notes: str = Field(
        ..., min_length=10, max_length=5000,
        description="Investigative findings, rationale, respondent submissions, or remediation orders."
    )


class ComplaintStatusUpdateRequest(BaseModel):
    """Payload for mutating complaint lifecycle status."""
    status: Literal[
        "submitted",
        "under_investigation",
        "under_review",
        "action_proposed",
        "escalated",
        "resolved",
        "dismissed",
    ] = Field(
        ..., description="Target lifecycle state."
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
```

---

### 4.2 Service Layer Architecture & Methods

The service methods can be implemented in a dedicated `ComplaintsService` (or attached to `administration_service`):

1. **`create_complaint`**:
   - Validates that `complainant_user_id` and `respondent_user_id` are distinct.
   - Validates that both users exist in the database.
   - Generates `complaint_reference` via `CMP-YYYYMMDD-XXXXXX`.
   - Formats `evidence_attachments` into `description` narrative if provided.
   - Sets initial status to `'submitted'`.
   - Inserts `Complaint` entity.
   - Emits `AdministrativeAction(action_type="complaint_submitted")`.
2. **`list_complaints`**:
   - Supports pagination (`limit`, `offset`), filtering by `status`, `complaint_category`, `respondent_user_id`, `complainant_user_id`.
   - Non-staff users can only query complaints where they are complainant or respondent.
3. **`get_complaint_detail`**:
   - Fetches complaint by ID with attached reviews ordered by `reviewed_at ASC`.
   - Enforces RBAC visibility.
4. **`update_complaint_status`**:
   - Enforces RBAC (`complaints_officer`, `compliance_officer`).
   - Maps `under_investigation` -> `under_review`, `action_proposed` -> `escalated`.
   - Enforces transition rules (cannot resolve/dismiss without `resolution_notes`; sets `resolved_at = now()`).
   - Conflict-of-interest check: reviewer cannot be complainant or respondent.
5. **`record_review_action`**:
   - Enforces RBAC (`complaints_officer`, `compliance_officer`).
   - Creates and attaches `ComplaintReview`.
   - Handles disciplinary dispatch based on `action_taken`:
     - `'warning_letter'`: logs administrative action, sends transactional notice.
     - `'practice_suspension_referral'`: verifies respondent is a professional; suspends practice via `moderation_service.suspend_professional_practice` (preserving APP-01).
     - `'platform_ban_referral'`: routes referral for account status update.
     - `'refund_recommendation'`: invokes `emit_refund_recommendation_signal` (preserving APP-02).
6. **`emit_refund_recommendation`**:
   - Emits `RefundRecommendedSignal` and logs `AdministrativeAction(action_type="refund_recommended_signal_emitted")`. Zero ledger mutation.

---

### 4.3 Router Endpoints & RBAC Matrix

The following endpoints should be mounted on `/api/v1/administration` and `/api/v1/admin`:

| Method | Endpoint Path | Allowed Roles | Summary & Invariants |
|---|---|---|---|
| `POST` | `/admin/complaints` | Authenticated users (`client`, `professional`, staff) | Ingests formal grievance; generates `CMP-YYYYMMDD-XXXXXX`. |
| `GET` | `/admin/complaints` | `complaints_officer`, `compliance_officer`, `platform_admin` | Lists paginated complaints with filters. |
| `GET` | `/admin/complaints/{id}` | `complaints_officer`, `compliance_officer`, or parties involved | Returns complaint detail and review history. |
| `PATCH`| `/admin/complaints/{id}/status` | `complaints_officer`, `compliance_officer` | Mutates lifecycle status; maps synonyms; records resolution notes. |
| `POST` | `/admin/complaints/{id}/reviews` | `complaints_officer`, `compliance_officer` | Appends review findings or disciplinary sanction. |
| `POST` | `/admin/complaints/{id}/remedies/refund` | `complaints_officer`, `compliance_officer` | Emits `RefundRecommendedSignal` to Group E (APP-02). |
| `POST` | `/admin/complaints/{id}/sanctions/suspend-practice` | `complaints_officer`, `compliance_officer` | Suspends practitioner practice decoupled from user account (APP-01). |

---

## 5. Verification Method

### 5.1 Verification Commands
To verify the implementation once coded, execute:

```powershell
# 1. Run unit test suite for Milestone M3 support and complaints
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/unit/test_f03_support_safeguarding.py -v

# 2. Run existing E2E complaints integration tests
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/e2e/test_group_f_e2e.py -k "complaint" -v

# 3. Run full regression across administrative test suites
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/unit/test_f01_admin_rbac.py backend/tests/unit/test_f02_moderation.py -v
```

### 5.2 Files to Inspect
- `backend/app/modules/administration/schemas.py`: Presence of `ComplaintCreateRequest`, `ComplaintReviewCreateRequest`, `ComplaintStatusUpdateRequest`, `ComplaintDTO`, `ComplaintDetailDTO`.
- `backend/app/modules/administration/service.py`: State transition mapping, reference generator, and review recording.
- `backend/app/modules/administration/router.py`: Route definitions and `require_admin_roles("complaints_officer", "compliance_officer")` guards.
- `backend/tests/unit/test_f03_support_safeguarding.py`: Unit test coverage for complaints intake, status mutations, conflict of interest rejections, practice suspensions, and refund signal emission.

### 5.3 Invalidation Conditions
The implementation must be considered INVALID if:
1. `complaint.status` is directly set to a value not accepted by `ck_complaint_status` without mapping, resulting in DB CheckConstraint failures.
2. Group F directly writes or modifies rows in `financial_ledgers`, `payments`, or ledger journal tables (violates APP-02).
3. Practice suspension or complaint resolution creates clinician verifications or therapist-client relationships (violates APP-01).
4. Staff without `complaints_officer` or `compliance_officer` roles can review or issue disciplinary sanctions.
5. Complainants or respondents are permitted to investigate or resolve their own complaints.
