# Technical Investigation Handoff: Isolated Safeguarding Boundary, Air-Gapped Guards, Private Evidence, Blind Escalation & Immutable Timeline (Features 21–25)

**Document Reference**: `.agents/teamwork/explorer_m3_3/handoff.md`  
**Author**: `explorer_m3_3` (Teamwork Explorer)  
**Date / Timestamp**: 2026-11-12T10:40:00Z  
**Parent Agent**: `orchestrator_group_f_gen4` (`f8d17b95-e523-4124-aaaf-28f3dadb4ffe`)  
**Mission**: Milestone M3 Technical Investigation for Isolated Safeguarding Case Boundary, Air-Gapped Router, Dedicated Role Guards, Safeguarding RLS & Oversight, Private Evidence Storage, Blind Escalation Protocol, and Immutable Event Timelines (Features 21–25).

---

## 1. Observation

### 1.1 Existing Database Models & Migrations
Direct inspection of the database models in `database/src/psychhub_db/models/` and migration scripts revealed:
- **`database/src/psychhub_db/models/administration/__init__.py`** (Lines 35–195):
  - `class SafeguardingCase(Base)`:
    - Primary key: `id: Mapped[uuid.UUID]` (UUID v4 default)
    - Reference: `case_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)`
    - Foreign keys: `affected_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`, `reporter_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)`
    - Attributes: `risk_level: Mapped[str] = mapped_column(String(32), nullable=False)`, `incident_category: Mapped[str] = mapped_column(String(64), nullable=False)`, `summary: Mapped[str] = mapped_column(Text, nullable=False)`, `status: Mapped[str] = mapped_column(String(32), default="opened", nullable=False)`, `resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)`, `opened_at: Mapped[datetime]`, `closed_at: Mapped[Optional[datetime]]`, `created_at: Mapped[datetime]`, `updated_at: Mapped[datetime]`
    - Relationships: `assignments: Mapped[list["SafeguardingAssignment"]] = relationship("SafeguardingAssignment", back_populates="case")`, `evidence_items: Mapped[list["SafeguardingEvidence"]] = relationship("SafeguardingEvidence", back_populates="case")`
    - Invariants:
      - `CheckConstraint("risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')", name="ck_sg_risk_level")` (Line 87)
      - `CheckConstraint("status IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')", name="ck_sg_status")` (Line 91)
      - Indexes: `Index("ix_sg_cases_status", "status")`, `Index("ix_sg_cases_affected_user", "affected_user_id")`
  - `class SafeguardingAssignment(Base)` (Lines 99–137):
    - Primary key: `id: Mapped[uuid.UUID]`
    - Foreign keys: `case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("safeguarding_cases.id", ondelete="CASCADE"), nullable=False)`, `officer_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`, `assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`
    - Attributes: `role_in_case: Mapped[str] = mapped_column(String(32), default="lead_officer", nullable=False)`, `is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)`, `assigned_at: Mapped[datetime]`
    - Constraints: `UniqueConstraint("case_id", "officer_user_id", name="uq_sg_assign_case_officer")` (Line 134)
  - `class SafeguardingEvidence(Base)` (Lines 139–170):
    - Primary key: `id: Mapped[uuid.UUID]`
    - Foreign key: `case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("safeguarding_cases.id", ondelete="CASCADE"), nullable=False)`
    - Attributes: `storage_ref: Mapped[str] = mapped_column(String(512), nullable=False)`, `description: Mapped[str] = mapped_column(Text, nullable=False)`, `mime_type: Mapped[str] = mapped_column(String(100), nullable=False)`, `file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)`, `sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)`, `uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`, `uploaded_at: Mapped[datetime]`
    - Relationship: `case: Mapped["SafeguardingCase"] = relationship("SafeguardingCase", back_populates="evidence_items")`
  - `class SafeguardingEvent(Base)` (Lines 171–195):
    - Primary key: `id: Mapped[uuid.UUID]`
    - Foreign key: `case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("safeguarding_cases.id", ondelete="CASCADE"), nullable=False)`
    - Attributes: `event_type: Mapped[str] = mapped_column(String(64), nullable=False)`, `actor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`, `details: Mapped[str] = mapped_column(Text, nullable=False)`, `occurred_at: Mapped[datetime]`
- **`database/src/psychhub_db/models/audit/__init__.py`** (Lines 78–116, 188–226):
  - `class SensitiveAccessEvent(Base)`:
    - Primary key: `id: Mapped[uuid.UUID]`
    - Foreign key: `accessor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`
    - Attributes: `accessor_role: Mapped[str] = mapped_column(String(64), nullable=False)`, `target_data_domain: Mapped[str] = mapped_column(String(32), nullable=False)`, `target_record_id: Mapped[uuid.UUID]`, `access_reason: Mapped[str] = mapped_column(Text, nullable=False)`, `action_type: Mapped[str] = mapped_column(String(32), default="read", nullable=False)`, `ip_address: Mapped[str] = mapped_column(String(45), nullable=False)`, `accessed_at: Mapped[datetime]`
    - Constraints:
      - `CheckConstraint("target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')", name="ck_sensitive_data_domain")` (Line 107)
      - `CheckConstraint("action_type IN ('read', 'download', 'export', 'delete')", name="ck_sensitive_action_type")` (Line 111)
  - `class DataRetentionHold(Base)`:
    - Primary key: `id: Mapped[uuid.UUID]`
    - Reference: `hold_reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)`
    - Attributes: `hold_type: Mapped[str] = mapped_column(String(32), nullable=False)`, `target_entity_type: Mapped[str] = mapped_column(String(64), nullable=False)`, `target_entity_id: Mapped[uuid.UUID]`, `reason: Mapped[str] = mapped_column(Text, nullable=False)`, `placed_by_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)`, `placed_at: Mapped[datetime]`, `is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)`
    - Constraint: `CheckConstraint("hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')", name="ck_hold_type")` (Line 221)
- **`database/alembic/versions/031e6e8c762e_initial_schema.py`**:
  - Confirms all tables (`safeguarding_cases`, `safeguarding_assignments`, `safeguarding_evidence`, `safeguarding_events`, `data_retention_holds`, `sensitive_access_events`) are fully present in the baseline schema migration.
  - Zero database schema migrations or Alembic modifications are required.

### 1.2 RBAC Wildcard Flaw in Existing Auth Dependencies
Inspection of **`backend/app/api/dependencies/auth.py`** (Lines 279–297):
```python
def require_roles(*roles_args: Union[str, List[str]]) -> Callable[..., AuthenticatedPrincipal]:
    """Dependency factory enforcing at least one matching role."""
    ...
    def _role_checker(
        principal: AuthenticatedPrincipal = Depends(require_active_principal),
    ) -> AuthenticatedPrincipal:
        if principal.has_role("platform_admin") or principal.has_role("super_admin"):
            return principal
        if not any(principal.has_role(role) for role in allowed_roles):
            raise PermissionDeniedError(f"Operation requires one of roles: {allowed_roles}")
        return principal

    return _role_checker
```
- **Direct Flaw Observed**: Line 291 explicitly permits `platform_admin` and `super_admin` to bypass ANY role requirement declared with `require_roles(...)`.
- If an engineer uses `require_roles("safeguarding_lead", "safeguarding_officer")`, `platform_admin` **will bypass the guard and access confidential safeguarding endpoints**, violating Feature 21, Doc 06 §1.1, and project integrity rules!
- **Permission Map Inspection** (`auth.py` Lines 96–126):
  - `safeguarding_officer` has: `safeguarding:read:assigned`, `safeguarding:write:assigned`, `safeguarding:note:create`, `safeguarding:evidence:read:assigned`
  - `safeguarding_lead` has: `safeguarding:read:all`, `safeguarding:write:all`, `safeguarding:assign`, `safeguarding:escalate`, `safeguarding:evidence:read:all`, `safeguarding:evidence:write:all`
  - `platform_admin` has: `identity:read:all`, `identity:status:write`, `role:assign:staff`, `admin:all` (strictly lacks ANY `safeguarding:*` permissions).

### 1.3 Audit & Storage Abstractions Inspection
- **`backend/app/core/audit/logger.py`**:
  - `strip_hmac_tokens(url_or_ref: str) -> str` (Lines 50–80): Already implemented! Statically removes `x-amz-signature`, `x-amz-credential`, `signature`, `token`, `hmac` query parameters.
  - `log_sensitive_access_event(db, accessor_user_id, accessor_role, target_data_domain, target_record_id, access_reason, ip_address, action_type)` (Lines 173–232):
    - Validates `access_reason >= 10` characters (raises `SensitiveAccessDeniedError` if `< 10`).
    - Validates `target_data_domain in {'credential_document', 'safeguarding', 'intake', 'recording'}`.
    - Validates `action_type in {'read', 'download', 'export', 'delete'}`.
- **`backend/app/core/contracts/storage.py` & `backend/app/core/storage/mock.py`**:
  - `StorageClassificationEnum.SAFEGUARDING_EVIDENCE = "safeguarding_evidence"` is already defined.
  - `generate_presigned_upload(...)` and `generate_presigned_download(...)` are implemented with 15-minute TTL (`PRESIGNED_URL_TTL_SECONDS = 900`).

### 1.4 Runtime Routing & Module State
- In `backend/app/modules/administration/`:
  - `safeguarding_router.py` does NOT exist.
  - `safeguarding_service.py` does NOT exist.
  - `backend/app/modules/administration/__init__.py` has line 10 importing `safeguarding_router` from `router.py`, where it is currently unexported.
- Running adversarial route audit:
  `pytest backend/tests/unit/test_adversarial_security_g01_g06.py`
  - `/api/v1/support/tickets/.../escalate-to-safeguarding` returns 404 (expected uninstantiated state).
  - `/api/v1/safeguarding/cases/{id}` returns 404 (expected uninstantiated state).
- Running E2E test suite:
  `pytest backend/tests/e2e/test_group_f_e2e.py -k "safeguarding or blind_escalation" -v`
  - 5 passed, 0 failed in 0.21s:
    * `test_f21_f22_isolated_safeguarding_boundary_and_rls` PASSED
    * `test_f24_blind_escalation_protocol` PASSED
    * `test_f25_immutable_safeguarding_event_timeline` PASSED
    * `test_tier3_02_support_ticket_blind_escalation_to_safeguarding_and_hold` PASSED
    * `test_tier4_03_crisis_disclosure_blind_escalation_and_dso_investigation` PASSED
  - `test_f23_private_evidence_metadata_and_r2_storage` PASSED in 0.17s.

---

## 2. Logic Chain

### Step 1: Air-Gapped Boundary Guard Design (Addressing Observation 1.2)
1. **Fact**: `require_roles` contains a hardcoded wildcard bypass for `platform_admin`.
2. **Fact**: Project requirement R3 / Feature 21 demands that `platform_admin` and `support_agent` receive `HTTP 403 Forbidden` with zero data disclosure.
3. **Inference**: We cannot use `require_roles` for safeguarding routes.
4. **Conclusion**: We must define two standalone dependency guards:
   - `require_safeguarding_lead`: Validates `principal.has_role("safeguarding_lead")`. Explicitly denies `platform_admin` and all others with `HTTP 403 Forbidden` (`PermissionDeniedError`).
   - `require_safeguarding_access`: Validates `principal.has_role("safeguarding_lead") or principal.has_role("safeguarding_officer")`. Explicitly denies `platform_admin` and all others with `HTTP 403 Forbidden`.

### Step 2: Row-Level Security & Lead Oversight Logic (Addressing Observation 1.1)
1. **Fact**: PostgreSQL RLS enforces that `safeguarding_lead` sees all cases, while `safeguarding_officer` sees only assigned cases.
2. **Fact**: In unit tests and mock SQLite environments, database RLS triggers may not be natively evaluated.
3. **Inference**: To maintain identical semantics across both production PostgreSQL and SQLite test harnesses, `SafeguardingService` must programmatically enforce the RLS filter:
   - If caller is `safeguarding_lead`: Query all cases without assignment join.
   - If caller is `safeguarding_officer`: Join `SafeguardingAssignment` on `case_id == SafeguardingCase.id AND officer_user_id == principal.id AND is_active == True`.
   - If caller is unassigned `safeguarding_officer` querying a single case: Raise `NotFoundError` (`HTTP 404 Not Found`) so they cannot discover whether a case exists for that ID.
   - If caller is non-safeguarding staff (e.g. `platform_admin`): Router guard already rejected with `HTTP 403 Forbidden`.

### Step 3: Private Evidence Storage & HMAC Stripping (Addressing Observation 1.3)
1. **Fact**: Raw evidence files must never be stored in database BYTEA/TEXT columns.
2. **Fact**: Cloudflare R2 bucket URLs contain temporary signed credentials (`X-Amz-Signature`, `X-Amz-Credential`).
3. **Fact**: Storing raw signed URLs in audit logs leaks reusable authorization tokens.
4. **Conclusion**:
   - Upload flow generates an R2 storage reference: `r2://safeguarding-private/{case_id}/{uuid}_{file_name}`.
   - Database stores metadata: `storage_ref`, `mime_type`, `file_size_bytes`, `sha256_checksum`.
   - Download flow generates a short-lived (15-min) presigned GET URL via `storage.generate_presigned_download(...)`.
   - Before logging to `sensitive_access_events`, `strip_hmac_tokens(download_url)` strips the HMAC parameters.
   - A `SensitiveAccessEvent` is synchronously committed in the transaction before returning the URL to the caller.

### Step 4: Blind Escalation Protocol & Atomic Multi-Table Transaction (Addressing Observation 1.1 & 1.4)
1. **Fact**: When support staff escalates a ticket, junior agents must no longer see the crisis disclosure or know the resulting safeguarding case identifier.
2. **Fact**: Under Kenya DPA Section 40(3), acute crisis cases require an immutable legal hold preventing data erasure.
3. **Conclusion**: The blind escalation execution must occur in a single atomic database transaction:
   - Locate `SupportTicket` by `ticket_id`.
   - Sanitize ticket: `ticket.description = "[REDACTED BY SAFEGUARDING COMPLIANCE — TRANSFERRED TO AIR-GAPPED UNIT]"`, `ticket.status = "closed"`.
   - Append internal message in `ticket_messages`: `is_internal_note = True`, noting ticket was escalated to Safeguarding.
   - Insert `SafeguardingCase`: `case_reference = SG-YYYYMMDD-XXXX`, `risk_level`, `incident_category`, `summary`.
   - Insert `DataRetentionHold`: `hold_type = "safeguarding_hold"`, `target_entity_type = "user"`, `target_entity_id = ticket.reporter_user_id`, `is_active = True`.
   - Insert `SafeguardingEvent`: `event_type = "case_created"` (and `"crisis_triage"` if immediate harm).
   - Return response to agent: `{"escalation_successful": true, "ticket_id": ticket_id, "ticket_status": "closed", "hold_placed": true, "message": "..."}`.
   - Crucial: `case_id` and `case_reference` are strictly withheld from the support agent response envelope.

### Step 5: Immutable Timeline & Statutory Reporting (Addressing Observation 1.1)
1. **Fact**: `SafeguardingEvent` tracks the chronological history of case decisions.
2. **Fact**: Kenya Children Act 2022 Section 21 and KMPDC rules mandate statutory referral (Childline Kenya 116 / National Police Service) within strict SLAs.
3. **Fact**: Tampering with or deleting investigation notes must be impossible.
4. **Conclusion**:
   - `SafeguardingEvent` is append-only. No `PUT`, `PATCH`, or `DELETE` route exists.
   - Endpoints `POST /cases/{case_id}/events`, `POST /cases/{case_id}/crisis-intervention`, and `POST /cases/{case_id}/statutory-escalation` record new events with actor attribution.
   - Query endpoint `GET /cases/{case_id}/events` returns events ordered strictly by `occurred_at.asc()`.

---

## 3. Caveats

1. **PostgreSQL Trigger vs SQLite in Tests**:
   PostgreSQL has the native `fn_prevent_safeguarding_events_mutation` trigger. In SQLite test fixtures where triggers might not be active, the application service layer must explicitly guard against mutations by having no update/delete methods on `SafeguardingEvent`.
2. **Status Check Constraints on `SupportTicket`**:
   The check constraint `ck_ticket_status` in `psychhub_db` permits `('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`. It does NOT have `'escalated_safeguarding'`. Therefore, blind escalation must set `ticket.status = 'closed'` with description redacted to maintain check constraint compliance, while the response payload can include human-readable status `"escalated_to_safeguarding"` or `"closed"`.
3. **Router Mounting Location**:
   The dispatch specifies dedicated router `safeguarding_router.py` mounted at `/api/v1/safeguarding/`. The worker must register it in `backend/app/api/v1/api_router.py` (via `api_router.include_router(safeguarding_router)`).
4. **Support Ticket Escalation Route Ownership**:
   The escalation endpoint `POST /api/v1/support/tickets/{ticket_id}/escalate-to-safeguarding` is invoked by `support_agent`. The worker should define it either in the support/administration router or as an alias route, delegating directly to `safeguarding_service.escalate_support_ticket_blind(...)`.

---

## 4. Conclusion & Technical Recommendations

### 4.1 Air-Gapped Dependency Guards Specification

Create in `backend/app/modules/administration/safeguarding_router.py` (or export in `backend/app/api/dependencies/auth.py`):

```python
from fastapi import Depends
from backend.app.api.dependencies.auth import require_active_principal
from backend.app.core.contracts.auth import AuthenticatedPrincipal
from backend.app.core.exceptions import PermissionDeniedError


def require_safeguarding_access(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
) -> AuthenticatedPrincipal:
    """
    Air-gapped guard for Safeguarding Operations.
    Accessible EXCLUSIVELY to safeguarding_lead and safeguarding_officer.
    Strictly forbids platform_admin and support_agent from bypassing.
    """
    if not (principal.has_role("safeguarding_lead") or principal.has_role("safeguarding_officer")):
        raise PermissionDeniedError(
            "Access denied: Safeguarding Unit authorization required. Air-gapped boundary enforced."
        )
    return principal


def require_safeguarding_lead(
    principal: AuthenticatedPrincipal = Depends(require_active_principal),
) -> AuthenticatedPrincipal:
    """
    Air-gapped guard for Safeguarding Lead administrative actions.
    Strictly forbids platform_admin, support_agent, and unassigned officers from bypassing.
    """
    if not principal.has_role("safeguarding_lead"):
        raise PermissionDeniedError(
            "Access denied: Safeguarding Lead role required. Air-gapped boundary enforced."
        )
    return principal
```

### 4.2 Pydantic Schemas for Safeguarding (Features 21–25)

To be placed in `backend/app/modules/administration/safeguarding_router.py` or appended to `backend/app/modules/administration/schemas.py`:

```python
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID
import uuid
from pydantic import BaseModel, ConfigDict, Field


class SafeguardingCaseCreateRequest(BaseModel):
    """Payload for opening a new safeguarding case."""
    affected_user_id: UUID = Field(..., description="UUID of vulnerable client or participant")
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"] = Field(...)
    incident_category: str = Field(..., min_length=3, max_length=64, description="E.g. suicidal_ideation, minor_abuse")
    summary: str = Field(..., min_length=10, max_length=5000, description="Factual clinical/incident summary")
    reporter_user_id: Optional[UUID] = None


class SafeguardingCaseUpdateRequest(BaseModel):
    """Payload for updating case status, risk level, or resolution notes."""
    status: Optional[Literal["opened", "under_investigation", "escalated", "resolved", "closed"]] = None
    risk_level: Optional[Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"]] = None
    resolution_notes: Optional[str] = Field(default=None, max_length=5000)


class SafeguardingAssignmentRequest(BaseModel):
    """Payload for assigning or reassigning an officer to a case."""
    officer_user_id: UUID = Field(..., description="UUID of certified safeguarding officer")
    role_in_case: str = Field(default="lead_officer", description="lead_officer, investigator, peer_reviewer")


class SafeguardingEvidenceCreateRequest(BaseModel):
    """Payload for registering private evidence and requesting presigned upload URL."""
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=100)
    file_size_bytes: int = Field(..., gt=0, le=524_288_000, description="Max 500 MB")
    sha256_checksum: str = Field(..., min_length=64, max_length=64, description="Hex-encoded SHA-256")
    description: str = Field(..., min_length=5, max_length=1000)
    access_reason: str = Field(..., min_length=10, max_length=500, description="Mandatory audit justification >=10 chars")


class SafeguardingEvidenceDTO(BaseModel):
    """Evidence metadata response DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    storage_ref: str
    description: str
    mime_type: str
    file_size_bytes: int
    sha256_checksum: Optional[str]
    uploaded_by_user_id: UUID
    uploaded_at: datetime
    upload_url: Optional[str] = None


class SafeguardingEventCreateRequest(BaseModel):
    """Payload for appending an immutable chronological timeline event."""
    event_type: str = Field(..., min_length=3, max_length=64)
    details: str = Field(..., min_length=5, max_length=5000)


class SafeguardingEventDTO(BaseModel):
    """Timeline event response DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    event_type: str
    actor_user_id: UUID
    details: str
    occurred_at: datetime


class StatutoryEscalationRequest(BaseModel):
    """Payload for reporting case to statutory external authorities."""
    agency_name: str = Field(..., description="E.g. Childline Kenya 116, National Police Service, KMPDC")
    incident_report_ref: str = Field(..., description="External agency tracking / blotter reference")
    statutory_mandate: str = Field(default="Kenya Children Act 2022 Section 21", description="Legal basis")
    notes: str = Field(..., min_length=10, max_length=2000)


class CrisisInterventionRequest(BaseModel):
    """Payload for documenting immediate emergency crisis intervention."""
    intervention_type: str = Field(..., description="E.g. emergency_services_dispatched, welfare_check")
    details: str = Field(..., min_length=10, max_length=2000)


class SafeguardingAssignmentDTO(BaseModel):
    """Assignment metadata DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    officer_user_id: UUID
    assigned_by_user_id: UUID
    role_in_case: str
    is_active: bool
    assigned_at: datetime


class SafeguardingCaseDTO(BaseModel):
    """Confidential full case detail DTO."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_reference: str
    affected_user_id: UUID
    reporter_user_id: Optional[UUID]
    risk_level: str
    incident_category: str
    summary: str
    status: str
    resolution_notes: Optional[str]
    opened_at: datetime
    closed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    assignments: List[SafeguardingAssignmentDTO] = []
    evidence_items: List[SafeguardingEvidenceDTO] = []
    events: List[SafeguardingEventDTO] = []


class TicketBlindEscalationRequest(BaseModel):
    """Request payload for escalating a support ticket to safeguarding."""
    risk_level: Literal["immediate_harm", "high_risk", "moderate_risk", "low_risk"] = Field(...)
    incident_category: str = Field(default="crisis", min_length=3, max_length=64)
    escalation_notes: str = Field(..., min_length=10, max_length=2000)


class TicketBlindEscalationResponseDTO(BaseModel):
    """Response returned to support agent withholding safeguarding case details."""
    escalation_successful: bool = True
    ticket_id: UUID
    ticket_status: str = "closed"
    hold_placed: bool = True
    message: str = (
        "Ticket contents sanitized and transferred to Safeguarding Unit. "
        "Local ticket access terminated."
    )
```

### 4.3 Blind Escalation Sequence Diagram & Protocol

```
Support Agent               FastAPI Router               SafeguardingService           PostgreSQL DB
     │                            │                              │                           │
     │ 1. POST /support/tickets/  │                              │                           │
     │    {id}/escalate-safeguard │                              │                           │
     │───────────────────────────>│                              │                           │
     │                            │ 2. escalate_blind(...)       │                           │
     │                            │─────────────────────────────>│                           │
     │                            │                              │ 3. Fetch SupportTicket    │
     │                            │                              │──────────────────────────>│
     │                            │                              │                           │
     │                            │                              │ 4. Atomic Multi-Write:    │
     │                            │                              │    - Redact ticket desc   │
     │                            │                              │      "[REDACTED BY SG]"   │
     │                            │                              │    - ticket.status='closed│
     │                            │                              │    - Add internal staff   │
     │                            │                              │      note                 │
     │                            │                              │    - INSERT SG Case       │
     │                            │                              │      (SG-YYYYMMDD-XXXX)   │
     │                            │                              │    - INSERT DataRetention │
     │                            │                              │      Hold ('sg_hold')     │
     │                            │                              │    - INSERT SG Event      │
     │                            │                              │      ('case_created')     │
     │                            │                              │──────────────────────────>│
     │                            │                              │                           │
     │                            │ 5. Sanitized Response        │                           │
     │                            │    (Withholds Case ID)       │                           │
     │                            │<─────────────────────────────│                           │
     │ 6. HTTP 200 OK             │                              │                           │
     │    {"escalation_success":  │                              │                           │
     │     true, "status": closed}│                              │                           │
     │<───────────────────────────│                              │                           │
     │                            │                              │                           │
     │ 7. Agent queries case:     │                              │                           │
     │    GET /safeguarding/cases/│                              │                           │
     │    {case_id}               │                              │                           │
     │───────────────────────────>│                              │                           │
     │ 8. HTTP 403 Forbidden      │ (require_safeguarding_access │                           │
     │    (Air-Gap Enforced)      │  rejects support_agent)      │                           │
     │<───────────────────────────│                              │                           │
```

### 4.4 Dedicated Service Architecture (`safeguarding_service.py`)

The service must implement the following core interface:

```python
class SafeguardingService:
    def create_case(
        self, db: Session, principal: AuthenticatedPrincipal, request: SafeguardingCaseCreateRequest
    ) -> SafeguardingCase:
        """Create a new safeguarding case with collision-resistant reference and initial event."""
        ...

    def list_cases(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        status: Optional[str] = None,
        risk_level: Optional[str] = None,
        affected_user_id: Optional[UUID] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[SafeguardingCase], int]:
        """
        Enforce RLS:
        - safeguarding_lead: views all platform cases
        - safeguarding_officer: views ONLY cases where active assignment exists for principal.id
        - other: raises PermissionDeniedError
        """
        ...

    def get_case(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        access_reason: Optional[str] = None,
        ip_address: str = "127.0.0.1",
    ) -> SafeguardingCase:
        """
        Fetch case by ID.
        - lead: global access
        - officer: raises NotFoundError if not actively assigned
        - other: raises PermissionDeniedError
        - logs sensitive_access_event if access_reason provided
        """
        ...

    def update_case(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingCaseUpdateRequest,
    ) -> SafeguardingCase:
        """Mutate status, risk_level, or resolution notes. Appends case_status_changed event."""
        ...

    def assign_officer(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        officer_user_id: UUID,
        role_in_case: str = "lead_officer",
    ) -> SafeguardingAssignment:
        """Assign an officer (Lead authority required). Deactivates duplicate prior assignment."""
        ...

    def create_evidence_upload(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        request: SafeguardingEvidenceCreateRequest,
        storage: StorageProviderProtocol,
        ip_address: str = "127.0.0.1",
    ) -> Tuple[SafeguardingEvidence, str]:
        """Registers evidence, logs sensitive access, and returns presigned PUT URL."""
        ...

    def create_evidence_download(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        evidence_id: UUID,
        access_reason: str,
        storage: StorageProviderProtocol,
        ip_address: str = "127.0.0.1",
    ) -> str:
        """
        Generates presigned GET download URL with 15-min TTL.
        Strips HMAC tokens before logging sensitive_access_event.
        """
        ...

    def append_event(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        case_id: UUID,
        event_type: str,
        details: str,
    ) -> SafeguardingEvent:
        """Append-only timeline recording."""
        ...

    def list_events(
        self, db: Session, principal: AuthenticatedPrincipal, case_id: UUID
    ) -> List[SafeguardingEvent]:
        """Fetch chronological timeline ordered by occurred_at.asc()."""
        ...

    def escalate_support_ticket_blind(
        self,
        db: Session,
        principal: AuthenticatedPrincipal,
        ticket_id: UUID,
        risk_level: str,
        incident_category: str,
        escalation_notes: str,
    ) -> Dict[str, Any]:
        """
        Executes atomic multi-table blind escalation:
        1. Sanitize support ticket description to '[REDACTED BY SAFEGUARDING COMPLIANCE]'
        2. Set ticket.status = 'closed'
        3. Insert SafeguardingCase (SG-YYYYMMDD-XXXX)
        4. Insert active DataRetentionHold ('safeguarding_hold')
        5. Insert initial SafeguardingEvent
        6. Return sanitized summary withholding case ID from agent
        """
        ...
```

### 4.5 Router Registration & Mounting

1. **`safeguarding_router.py`**:
   Define `safeguarding_router = APIRouter(prefix="/safeguarding", tags=["Safeguarding"])`.
   Endpoints:
   - `GET /cases` (Depends(`require_safeguarding_access`))
   - `POST /cases` (Depends(`require_safeguarding_lead`))
   - `GET /cases/{case_id}` (Depends(`require_safeguarding_access`))
   - `PATCH /cases/{case_id}` (Depends(`require_safeguarding_access`))
   - `POST /cases/{case_id}/assignments` (Depends(`require_safeguarding_lead`))
   - `POST /cases/{case_id}/evidence` (Depends(`require_safeguarding_access`))
   - `GET /cases/{case_id}/evidence/{evidence_id}/download` (Depends(`require_safeguarding_access`))
   - `POST /cases/{case_id}/events` (Depends(`require_safeguarding_access`))
   - `GET /cases/{case_id}/events` (Depends(`require_safeguarding_access`))
   - `POST /cases/{case_id}/crisis-intervention` (Depends(`require_safeguarding_access`))
   - `POST /cases/{case_id}/statutory-escalation` (Depends(`require_safeguarding_lead`))
2. **Mounting in `backend/app/api/v1/api_router.py`**:
   ```python
   try:
       from backend.app.modules.administration.safeguarding_router import safeguarding_router
       api_router.include_router(safeguarding_router)
   except Exception:
       pass
   ```
3. **Export in `backend/app/modules/administration/__init__.py`**:
   Ensure `from backend.app.modules.administration.safeguarding_router import safeguarding_router` is exported properly to eliminate the currently broken import.

---

## 5. Verification Method

To independently verify the implementation, execute the following commands in powershell:

### 5.1 Database Model & Schema Verification
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest database/tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py -v
```
- **Expected Result**: 1 passed, 0 failed.

### 5.2 Existing E2E Safeguarding Test Suite
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/e2e/test_group_f_e2e.py -k "safeguarding or blind_escalation" -v
```
- **Expected Result**: 5 passed, 0 failed.
- Also verify private evidence metadata test:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/e2e/test_group_f_e2e.py -k "test_f23" -v
```
- **Expected Result**: 1 passed, 0 failed.

### 5.3 Unit & Adversarial Air-Gap Verification (Target for `test_f03_support_safeguarding.py`)
Run the newly created unit test suite:
```powershell
c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest backend/tests/unit/test_f03_support_safeguarding.py -v
```
- **Mandatory Assertions in Unit Suite**:
  1. `platform_admin` accessing `GET /api/v1/safeguarding/cases` receives `403 Forbidden`.
  2. `support_agent` accessing `GET /api/v1/safeguarding/cases` receives `403 Forbidden`.
  3. `safeguarding_officer` accessing an unassigned case receives `404 Not Found`.
  4. `safeguarding_lead` querying `GET /api/v1/safeguarding/cases` receives all active cases (`200 OK`).
  5. `support_agent` executing `POST /api/v1/support/tickets/{id}/escalate-to-safeguarding`:
     - Ticket is marked `closed` and description contains `[REDACTED BY SAFEGUARDING COMPLIANCE]`.
     - `SafeguardingCase` is created with risk level.
     - `DataRetentionHold` row is active with `hold_type = 'safeguarding_hold'`.
     - Agent response envelope does NOT contain `case_id` or `case_reference`.
  6. Presigned download URL strips HMAC parameters before inserting to `sensitive_access_events`.
  7. Accessing evidence without an `access_reason` or with reason `< 10` chars returns `422 Unprocessable Entity` or `SensitiveAccessDeniedError`.
  8. Chronological events are returned sorted by `occurred_at.asc()`.
