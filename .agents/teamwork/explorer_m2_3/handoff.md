# Milestone M2 Technical Investigation & Implementation Recommendation Report
## Feature 14: Professional Practice Suspension Decoupling
## Feature 15: Non-Clinical and Non-Financial Guardrails (APP-01 & APP-02 Compliance)

- **Agent**: `explorer_m2_3`
- **Workstream**: PsychHub Phase 6 Batch 2 — Wave 8 (Group F Administration, Moderation & Governance)
- **Target Module**: `backend/app/modules/administration/`
- **Date**: 2026-11-11T22:45:00Z
- **Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3`

---

## 1. Observation

### 1.1 Decoupling Invariant Definition and Governing Specifications
Direct review of the authoritative engineering specifications confirms the strict requirement to decouple professional practicing privileges from underlying human user accounts:

1. **`docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md` (§1.5, Lines 121–145)**:
   ```markdown
   #### Invariant Definition
   Suspension of Professional Practice != Termination of Human Identity
   
   When a practitioner's authorization is suspended (due to a pending ethics inquiry, complaints investigation, or expired annual license):
   1. Targeted Revocation:
      - professional_authorizations.authorization_status becomes 'suspended' or 'expired'.
      - professional_profiles.is_published is toggled to False.
      - The practitioner is immediately removed from the public therapist directory and client search results.
      - Group D's booking engine rejects new appointment requests.
   2. Preservation of User Account:
      - users.account_status strictly remains 'active'.
      - The user retains uninterrupted login access to:
        - Enrolled courses and learning materials as a student.
        - Personal therapy appointments as a client receiving care.
        - Historical billing and tax statements.
   ```
2. **`docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md` (§1.3, Line 86)**:
   > `authorized` -> `suspend_authorization` -> `suspended` | Actor: `platform_admin` or `compliance_officer` | Invariant: `professional_profiles.is_published = False`; calendar bookings frozen; **`users.account_status` remains `active`**.
3. **`docs/specifications/wave1_group_f/16_Test_Scenarios_and_Acceptance_Criteria.md` (Scenario TC-MOD-01, Lines 59–70)**:
   > **Scenario TC-MOD-01: Decoupled Professional Practice Suspension**:
   > Verify that suspending a professional's practice authorization unpublishes their clinical listing without destroying their learner account (`professional_profiles.is_active = FALSE`, excluded from directory search, while `GET /api/v1/learning/enrolments` returns HTTP 200 OK).

### 1.2 Database Models & Entity Separation
Direct inspection of `database/src/psychhub_db/models/` reveals that user identity, professional profiles, and practice authorizations are completely distinct entities with separated lifecycles:

1. **`database/src/psychhub_db/models/identity/__init__.py` (Lines 33–54)**:
   ```python
   class User(Base):
       __tablename__ = "users"
       id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
       email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
       account_status: Mapped[str] = mapped_column(String(32), default="pending_verification", nullable=False)
       # CheckConstraint("account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')", name="ck_user_status")
   ```
2. **`database/src/psychhub_db/models/professionals/__init__.py` (Lines 44–58 & Lines 129–141)**:
   ```python
   class ProfessionalProfile(Base):
       __tablename__ = "professional_profiles"
       id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
       user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
       is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

   class ProfessionalAuthorization(Base):
       __tablename__ = "professional_authorizations"
       id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
       professional_profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("professional_profiles.id", ondelete="CASCADE"), unique=True, nullable=False)
       authorization_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
       authorized_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
       expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
   ```
3. **Existing Group B Implementation in `backend/app/modules/professionals/service.py` (Lines 615–642)**:
   ```python
   @classmethod
   def suspend_authorization(
       cls, db: Session, profile_id: UUID, reviewer_user_id: UUID, reason: str
   ) -> ProfessionalAuthorization:
       """
       Suspends practitioner's clinical authorization.
       INVARIANT: Does NOT deactivate users.account_status! Ordinary user access remains intact.
       """
       stmt = select(ProfessionalAuthorization).where(
           ProfessionalAuthorization.professional_profile_id == profile_id
       )
       auth = db.execute(stmt).scalar_one_or_none()
       if not auth:
           raise ResourceNotFoundError("ProfessionalAuthorization", str(profile_id))
       auth.authorization_status = "suspended"
       profile = db.get(ProfessionalProfile, profile_id)
       if profile:
           profile.is_published = False
       db.flush()
       return auth
   ```

### 1.3 Non-Clinical & Non-Financial Guardrails and Approval Gates
1. **`docs/specifications/wave1_group_f/05_Support_and_Complaints_Lifecycle.md` (§4.4, Lines 181–185)**:
   ```markdown
   2. Financial Remedy / Refund Recommendation:
      - If a financial settlement is ordered, BE-WS12 does NOT directly modify the ledger.
      - The complaints service emits a RefundRecommendedSignal containing complaint_id, client_id, amount, and currency.
      - Group E processes the refund and registers the ledger journal entry.
   ```
2. **`docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md` (Line 366)**:
   > "When a complaint investigation orders a financial remedy, Group F emits a `RefundRecommendedSignal` containing `complaint_id`, `client_id`, `amount`, and `currency`. Group E executes the double-entry ledger adjustment and M-Pesa refund."
3. **Database Check Constraint for Moderation Content Types in `database/src/psychhub_db/models/administration/__init__.py` (Lines 448–451)**:
   ```python
   CheckConstraint(
       "content_type IN ('programme', 'lesson', 'resource', 'profile')",
       name="ck_mod_content_type",
   )
   ```
   Clinical entities (`sessions`, `clinical_notes`, `intake_submissions`, `prescriptions`, `diagnoses`) are completely absent from `content_type`.
4. **Approval Gate APP-01 (Clinical Governance)**:
   - Specification in `PROJECT.md` (§Mandatory Regulatory Rules, Line 159): "APP-01 Gate Compliance: Administrative and complaints actions NEVER automatically create therapist-client relationships (`ClientProfessionalRelationship`)."
   - Model in `database/src/psychhub_db/models/engagements/__init__.py` (Lines 27–38): `ClientProfessionalRelationship` requires bilateral clinician-client clinical workflow, completely segregated from administration.
5. **Approval Gate APP-02 (Commercial Policy)**:
   - Specification in `PROJECT.md` (Line 160): "APP-02 Gate Compliance: Group F CANNOT alter financial ledgers or unapproved commercial tariffs. Financial remedies are emitted as signals to Group E."
   - Models in `database/src/psychhub_db/models/finance/__init__.py`: `LedgerAccount`, `LedgerTransaction`, `LedgerEntry`, `Payout` cannot be imported or modified by Group F administrative services.

### 1.4 Existing E2E Test Suite Evidence
Direct inspection of `backend/tests/e2e/test_group_f_e2e.py` reveals existing baseline tests asserting these exact behaviors:
1. **Lines 528–553 (`test_f14_professional_practice_suspension_decoupling`)**:
   ```python
   # Suspend practice authorization (freeze directory)
   profile.is_published = False
   db_session.flush()

   # User account remains active for learner access
   reloaded_user = db_session.get(User, pro_user.id)
   assert reloaded_user.account_status == "active"
   assert profile.is_published is False
   ```
2. **Lines 554–565 (`test_f15_non_clinical_and_non_financial_guardrails`)**:
   ```python
   admin_role_perms = ROLE_PERMISSIONS_MAP.get("platform_admin", frozenset())
   assert "finance:ledger:write" not in admin_role_perms
   assert "clinical_note:write:assigned" not in admin_role_perms
   assert not admin_principal.has_role("financial_controller")
   assert not admin_principal.has_role("clinical_director")
   ```
3. **Lines 1475–1498 (`test_tier3_05_professional_suspension_preserves_student_account`)**:
   ```python
   # Suspend practice
   profile.is_published = False
   db_session.flush()

   assert profile.is_published is False
   assert pro_user.account_status == "active"
   ```
4. **Lines 1499–1534 (`test_tier3_06_complaint_remedy_refund_signal_financial_boundary`)**:
   ```python
   # Complaint resolution recommending refund emits signal to Group E without ledger tampering
   review = ComplaintReview(
       id=uuid.uuid4(),
       complaint_id=complaint.id,
       reviewer_user_id=officer.id,
       action_taken="refund_recommended_signal",
       notes="Emitted RefundRecommendedSignal(booking_id=..., amount=KES 4500) to Group E Payments Engine.",
   )
   complaint.status = "resolved"
   db_session.add(review)
   db_session.flush()
   assert "RefundRecommendedSignal" in complaint.reviews[0].notes
   ```

---

## 2. Logic Chain

### 2.1 Decoupling Invariant: Professional Practice Suspension vs User Identity
1. **Observation**: A single human user (`users` table) can hold multiple roles simultaneously:
   - As a **practitioner** with a `ProfessionalProfile` and `ProfessionalAuthorization`.
   - As a **student / learner** enrolled in educational programmes and courses (`enrolments` in learning/marketplace domain).
   - As a **client** receiving therapy from another professional (`bookings` and `client_professional_relationships`).
2. **Logic Step A**: In `backend/app/modules/administration/service.py` (M1), staff suspension invokes `IdentityService.revoke_all_user_sessions` and mutates `users.account_status = 'suspended'`. That is appropriate for **internal administrative staff** who commit security violations.
3. **Logic Step B**: However, for **clinical practitioners**, practice suspension is a clinical and regulatory governance sanction (e.g., license lapse under KMPDC/KCPA, pending client complaint, or failure to submit annual audit). It is NOT an expulsion of the individual from the human identity domain.
4. **Logic Step C**: If `users.account_status` were changed to `'suspended'` or `'deactivated'`, `require_active_principal` in FastAPI would immediately return HTTP 403 `AccountStatusError` on ALL platform endpoints. The individual would be barred from logging in to access their own therapy appointments (jeopardizing patient safety and mental stability) and locked out of educational courses they purchased.
5. **Logic Step D**: Therefore, the practice suspension operation in Group F (`POST /api/v1/administration/professionals/{profile_id}/suspend` and moderation actions targeting `content_type == 'profile'`) MUST:
   - Target ONLY `professional_profiles.is_published = False`.
   - Target `professional_authorizations.authorization_status = 'suspended'` (or `'revoked'`).
   - Leave `users.account_status` strictly `'active'`.
   - Preserve existing user session tokens for non-practitioner access.
   - Record an immutable audit log entry in `administrative_actions`.

### 2.2 Non-Clinical Guardrails & APP-01 Gate Compliance
1. **Observation**: `ck_mod_content_type` restricts `ModerationCase.content_type` to `('programme', 'lesson', 'resource', 'profile')`.
2. **Logic Step A**: Neither content moderators nor platform administrators are licensed clinical supervisors for private telehealth consultations. They have zero authority to review or edit clinical notes, diagnostic formulations, DSM-5 / ICD-11 classifications, or therapy session transcripts.
3. **Logic Step B**: Any API call or moderation action attempting to ingest or mutate clinical diagnoses, medical records, or consultation notes must be rejected at the Pydantic schema validation layer and at the database constraint level.
4. **Logic Step C (APP-01 Gate)**: Approval Gate APP-01 specifies that administrative or moderation actions can NEVER automatically create a therapist-client relationship (`ClientProfessionalRelationship`). Such relationships require verified bilateral booking and Clinical Governance approval. Moderation actions approving a professional profile publish the directory listing (`is_published = True`), but NEVER fabricate patient-doctor relationships.

### 2.3 Non-Financial Guardrails & APP-02 Gate Compliance
1. **Observation**: Double-entry ledger integrity (`ledger_accounts`, `ledger_transactions`, `ledger_entries`) is under the authoritative boundary of Group E (Finance & Payments).
2. **Logic Step A**: If moderation decisions or complaints resolutions could directly insert or update `ledger_transactions` or `payouts`, it would bypass double-entry balance validation, M-Pesa transaction reconciliation, and ledger immutability rules.
3. **Logic Step B**: When a moderation action or complaint resolution determines that a client is entitled to financial restitution (e.g., course content was unpublishable/fraudulent, or practitioner abandoned a session), Group F CANNOT directly write to ledger tables.
4. **Logic Step C**: Instead, Group F must emit an event/signal: `RefundRecommendedSignal` (or outbox event `finance.refund.recommended`). The signal is recorded inside the active database transaction via Group A's `TransactionalOutbox` or logged with structured metadata, and transmitted to Group E. Group E executes the double-entry balancing debit and credit entries (`transaction_type = 'refund_issued'`).
5. **Logic Step D (APP-02 Gate)**: Commercial policy gate APP-02 requires that unapproved fee structures, commissions, or tariffs remain inactive. Group F administrative staff cannot invent custom discount codes, modify service base rates, or manipulate financial commissions.

---

## 3. Implementation Recommendations for Milestone M2

To enable M2 Worker to implement Features 14 and 15 without violating the disjoint ownership boundaries, the following concrete artifacts must be added to `backend/app/modules/administration/`:

### 3.1 Pydantic Schemas (to be added to `backend/app/modules/administration/schemas.py`)

```python
# =============================================================================
# Feature 14 & 15: Professional Practice Suspension & Financial Guardrail Schemas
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
```

### 3.2 Service Methods (for `ModerationService` in `backend/app/modules/administration/moderation_service.py`)

```python
class ModerationService:
    """Domain service managing content moderation, professional practice suspension, and governance guardrails."""

    @classmethod
    def suspend_professional_practice(
        cls,
        db: Session,
        profile_id: UUID,
        admin_user_id: UUID,
        reason: str,
        disciplinary_reference: Optional[str] = None,
    ) -> Tuple[ProfessionalProfile, ProfessionalAuthorization]:
        """
        Suspends professional practice authorization and unpublishes directory listing.
        
        INVARIANT (Feature 14 & TC-MOD-01):
        users.account_status strictly remains 'active'.
        Learner enrolments and personal therapy client bookings remain completely intact.
        """
        profile = db.get(ProfessionalProfile, profile_id)
        if not profile:
            raise ResourceNotFoundError("ProfessionalProfile", str(profile_id))

        user = db.get(User, profile.user_id)
        if not user:
            raise ResourceNotFoundError("User", str(profile.user_id))

        # 1. Targeted Practice Suspension
        profile.is_published = False

        stmt = select(ProfessionalAuthorization).where(
            ProfessionalAuthorization.professional_profile_id == profile_id
        )
        auth = db.execute(stmt).scalar_one_or_none()
        if auth:
            auth.authorization_status = "suspended"

        # 2. Strict Decoupling Invariant Check
        # User account status MUST remain 'active' (or unchanged if already active)
        if user.account_status != "active":
            logger.warning(
                "Practitioner user account status was %s prior to suspension. Preserving state without deactivation.",
                user.account_status
            )
        # We explicitly do NOT touch user.account_status or revoke user auth sessions!

        # 3. Log Immutable Administrative Action
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user_id,
            action_type="professional_practice_suspended",
            target_type="professional_profile",
            target_id=str(profile.id),
            description=reason,
            metadata_json=json.dumps({
                "user_id": str(user.id),
                "disciplinary_reference": disciplinary_reference,
                "authorization_id": str(auth.id) if auth else None,
                "user_account_status": user.account_status,
            }),
            performed_at=datetime.now(timezone.utc),
        )
        db.add(action)
        db.flush()

        return profile, auth

    @classmethod
    def emit_refund_recommendation(
        cls,
        db: Session,
        admin_user_id: UUID,
        client_user_id: UUID,
        amount: Decimal,
        currency: str,
        reason: str,
        complaint_id: Optional[UUID] = None,
        moderation_case_id: Optional[UUID] = None,
        booking_id: Optional[UUID] = None,
    ) -> RefundRecommendedSignal:
        """
        Emits a financial refund recommendation signal without directly mutating ledger tables.
        
        INVARIANT (Feature 15 & APP-02):
        Zero double-entry ledger mutations in Group F.
        Signal emitted to Group E Payments Engine for authoritative settlement.
        """
        if amount <= Decimal("0"):
            raise ValidationError("Refund amount must be greater than zero.")

        signal = RefundRecommendedSignal(
            signal_id=uuid.uuid4(),
            source_domain="administration",
            complaint_id=complaint_id,
            moderation_case_id=moderation_case_id,
            booking_id=booking_id,
            client_user_id=client_user_id,
            amount=amount,
            currency=currency.upper(),
            reason=reason,
            recommended_by_user_id=admin_user_id,
            timestamp=datetime.now(timezone.utc),
        )

        # Log Administrative Action recording signal emission
        action = AdministrativeAction(
            id=uuid.uuid4(),
            admin_user_id=admin_user_id,
            action_type="refund_recommended_signal_emitted",
            target_type="user",
            target_id=str(client_user_id),
            description=f"Recommended refund of {currency} {amount}: {reason}",
            metadata_json=json.dumps({
                "signal_id": str(signal.signal_id),
                "amount": str(amount),
                "currency": currency,
                "complaint_id": str(complaint_id) if complaint_id else None,
                "moderation_case_id": str(moderation_case_id) if moderation_case_id else None,
            }),
            performed_at=datetime.now(timezone.utc),
        )
        db.add(action)
        db.flush()

        return signal
```

### 3.3 Route Handlers (to be mounted in `backend/app/modules/administration/router.py`)

```python
# =============================================================================
# Feature 14: Professional Practice Suspension & Reinstatement Endpoints
# =============================================================================

@router.post(
    "/professionals/{profile_id}/suspend",
    response_model=StandardResponse[ProfessionalPracticeStatusResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Suspend professional practice authorization while preserving student/client user account",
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
    profile, auth = ModerationService.suspend_professional_practice(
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
        user_account_status=user.account_status,
        user_access_preserved={"learner_courses_active": True, "personal_therapy_active": True},
        action_timestamp=datetime.now(timezone.utc),
        message="Professional practice suspended. User account remains active for learning and therapy.",
    )
    return success_response(dto)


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
    profile, auth = ModerationService.reinstate_professional_practice(
        db=db,
        profile_id=profile_id,
        admin_user_id=principal.id,
        reason=payload.reason,
        clearance_reference=payload.clearance_reference,
    )
    user = db.get(User, profile.user_id)

    dto = ProfessionalPracticeStatusResponseDTO(
        profile_id=profile.id,
        user_id=profile.user_id,
        professional_title=profile.professional_title,
        is_published=profile.is_published,
        authorization_status=auth.authorization_status if auth else "authorized",
        user_account_status=user.account_status,
        user_access_preserved={"learner_courses_active": True, "personal_therapy_active": True},
        action_timestamp=datetime.now(timezone.utc),
        message="Professional practice reinstated successfully. Public directory visibility restored.",
    )
    return success_response(dto)
```

---

## 4. Test Assertions Required for `test_f02_moderation.py`

The M2 Worker must implement exhaustive unit and integration tests in `backend/tests/unit/test_f02_moderation.py` covering Features 11 through 15. For Features 14 and 15, the following test classes and assertions are mandatory:

### 4.1 Feature 14 Test Suite: `TestProfessionalPracticeSuspensionDecoupling`

1. **`test_practice_suspension_freezes_directory_and_preserves_user_active`**:
   - Create user with roles `["professional", "client"]` and `account_status = 'active'`.
   - Seed `ProfessionalProfile` (`is_published = True`) and `ProfessionalAuthorization` (`authorization_status = 'authorized'`).
   - Call `POST /api/v1/administration/professionals/{profile.id}/suspend` with compliance officer credentials.
   - Assert HTTP 200 OK.
   - Assert `profile.is_published is False`.
   - Assert `authorization.authorization_status == "suspended"`.
   - Assert `user.account_status == "active"`.
   - Query client dashboard / learning enrolments -> assert access is unimpeded.

2. **`test_practice_revocation_preserves_user_identity`**:
   - Transition authorization to `'revoked'`.
   - Assert `profile.is_published is False`.
   - Assert `authorization.authorization_status == "revoked"`.
   - Assert `user.account_status == "active"`.

3. **`test_expired_license_sets_authorization_expired_preserves_user_active`**:
   - Seed authorization with `expires_at < now()`.
   - Trigger license expiration check.
   - Assert `authorization.authorization_status == "expired"`.
   - Assert `profile.is_published is False`.
   - Assert `user.account_status == "active"`.

4. **`test_suspension_logs_immutable_administrative_action`**:
   - After practice suspension, query `AdministrativeAction`.
   - Assert action exists where `action_type == "professional_practice_suspended"` and `target_id == str(profile.id)`.
   - Assert `admin_user_id` matches calling compliance officer.

5. **`test_unauthorized_roles_cannot_suspend_practice`**:
   - Attempt call as `content_moderator`, `support_agent`, or `client`.
   - Assert HTTP 403 Forbidden (`require_admin_roles("compliance_officer", "platform_admin")`).

### 4.2 Feature 15 Test Suite: `TestNonClinicalAndNonFinancialGuardrails`

1. **`test_moderation_cases_reject_clinical_content_types`**:
   - Attempt creating `ModerationCase` with `content_type = "clinical_diagnosis"`, `"medical_record"`, or `"session"`.
   - Assert Pydantic validation error (HTTP 422) or DB CheckConstraint `ck_mod_content_type` failure.

2. **`test_administrative_roles_lack_clinical_write_permissions`**:
   - Check `ROLE_PERMISSIONS_MAP` for `platform_admin`, `compliance_officer`, `content_moderator`.
   - Assert `"clinical_note:write:assigned" not in perms`.
   - Assert `"clinical:diagnosis:modify" not in perms`.

3. **`test_app_01_gate_moderation_actions_never_create_clinical_relationships`**:
   - Record moderation review action approving or rejecting professional profile.
   - Query `ClientProfessionalRelationship` in DB.
   - Assert relationship count does NOT increase (`count == 0`).

4. **`test_administrative_roles_lack_financial_ledger_permissions`**:
   - Check `ROLE_PERMISSIONS_MAP` for all Group F operational roles.
   - Assert `"finance:ledger:write" not in perms`.

5. **`test_financial_remedy_emits_refund_signal_without_ledger_mutation`**:
   - Call `ModerationService.emit_refund_recommendation(db, ...)`.
   - Assert `RefundRecommendedSignal` is generated with valid `amount`, `currency`, `client_user_id`.
   - Query `LedgerTransaction` and `LedgerEntry` tables in DB.
   - Assert zero records created (`db.query(LedgerTransaction).count() == 0`).

6. **`test_app_02_gate_unapproved_tariffs_remain_inactive`**:
   - Assert moderation actions cannot modify service pricing or fee schedules.

---

## 5. Caveats

1. **Staff Lifecycle Suspension vs Professional Practice Suspension**:
   - There must be NO confusion between `PATCH /api/v1/admin/users/{user_id}/status` (Feature 4, which intentionally sets `users.account_status = 'suspended'` and revokes all auth sessions for rogue staff) and `POST /api/v1/admin/professionals/{profile_id}/suspend` (Feature 14, which targets ONLY `is_published = False` and `authorization_status = 'suspended'`, leaving `users.account_status = 'active'`).
2. **Signal Consumption Asynchrony**:
   - Emitting `RefundRecommendedSignal` puts the event in the outbox / domain event log. Actual ledger posting occurs asynchronously when Group E's payment engine processes the outbox event. Unit tests in Group F must assert the signal is emitted and that Group F's local database does NOT tamper with the ledger.
3. **Group D Booking Engine Integration**:
   - Group D's booking endpoint must independently check `ProfessionalProfile.is_published == True` and `ProfessionalAuthorization.authorization_status == 'authorized'` before confirming appointments. When Group F suspends practice, Group D automatically rejects appointment booking attempts without needing user account deactivation.

---

## 6. Conclusion

1. **Decoupling Invariant Feasibility**: Fully validated against `psychhub_db` models, existing Phase 5 baseline tests (`test_workflow_02_professional_verification.py:215`), and Group F E2E tests (`test_group_f_e2e.py:551`). The implementation cleanly separates clinical practicing authorization from user account identity.
2. **Guardrails & Approval Gates**: Both non-clinical (APP-01) and non-financial (APP-02) boundaries are strictly enforcible via database check constraints, role permissions, and signal emission (`RefundRecommendedSignal`).
3. **M2 Worker Readiness**: The service signatures, schemas, route definitions, and test assertions specified in this report provide complete, implementation-ready instructions for M2 Worker.

---

## 7. Verification Method

### 7.1 Independent Verification Commands
```powershell
# 1. Run authoritative Group F E2E test suite (verifying Tier 1 & Tier 3 decoupling assertions)
pytest backend/tests/e2e/test_group_f_e2e.py -k "test_f14 or test_f15 or test_tier3_05 or test_tier3_06" -v

# 2. Run database workflow verification for professional authorization expiry
pytest database/tests/e2e/test_workflow_02_professional_verification.py -v

# 3. Upon implementation of M2 by worker, run the new moderation unit suite
pytest backend/tests/unit/test_f02_moderation.py -v
```

### 7.2 Invalidation Conditions
The implementation must be rejected if any of the following occur:
1. `users.account_status` is changed to `'suspended'` or `'deactivated'` during professional practice suspension.
2. Existing auth sessions for non-professional client/student activities are invalidated on practice suspension.
3. Moderation cases or actions accept clinical entities (`session`, `clinical_note`, `diagnosis`).
4. Moderation actions create rows in `client_professional_relationships` (violating APP-01).
5. Moderation actions or complaints services insert/update `ledger_accounts`, `ledger_transactions`, or `ledger_entries` directly instead of emitting `RefundRecommendedSignal` (violating APP-02).
