# Professional Vetting & Programme Moderation Workflows

**Document Reference**: `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M1)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:00:00Z  
**Governing Baselines**: Phase 2 Functional Specification, Phase 3 Business Logic & Operational Workflows, Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, E2E Test Suites (`test_workflow_02_professional_verification.py`, `test_workflow_03_programme_hierarchy.py`).

---

## 1. Professional Vetting & Regulatory Credential Verification

### 1.1 Operating Context & Regulatory Authority in Kenya
In the Republic of Kenya, mental health professionals and clinical practitioners are legally regulated under statutory boards established by Acts of Parliament:
1. **Kenya Medical Practitioners and Dentists Council (KMPDC)**: Governs psychiatrists and medical mental health specialists under the Medical Practitioners and Dentists Act (Cap 253).
2. **Kenya Psychological Association (KPA)**: Standard-setting and professional accreditation authority for clinical, counseling, and neuropsychologists.
3. **Kenya Counsellors and Psychologists Association (KCPA)**: Statutory regulatory authority governing counseling psychologists under the Counsellors and Psychologists Act (No. 14 of 2014).

PsychHub operates as a regulated digital health platform; therefore, every practitioner offering clinical therapy, consultations, or paid counseling must possess verified statutory credentials before their directory listing is published.

---

### 1.2 Formal Professional Application & Authorization State Machine

The professional practitioner lifecycle spans two coupled domain entities:
- **`ProfessionalApplication`**: The initial vetting and onboarding application.
- **`ProfessionalAuthorization`**: The ongoing legal license to practice on the platform.

```
                         [ Draft Application ]
                                   │
                                   │ submit_application
                                   │ Guard: Category selected, personal statement
                                   │        provided, licensing docs attached if mandatory
                                   ▼
                            [ Submitted ]
                                   │
                                   │ claim_review
                                   │ Trigger: Credential verifier claims case
                                   ▼
                         [ Under Review ] ◄─────────────────────────┐
                                   │                                │
            ┌──────────────────────┼──────────────────────┐         │ resubmit_documents
            │                      │                      │         │
            ▼ reject_application   ▼ request_resubmission ▼         │
       [ Rejected ]         [ Resubmission Req ] ─────────┴─────────┘
      (Ineligible,               (Illegible upload,
       forged cert)               missing license)
            │
            ▼ approve_application (Guard: All credentials verified via board lookup)
       [ Approved ]
            │
            │ issue_authorization
            │ Side-effect: Create ProfessionalAuthorization row,
            │              Set professional_profiles.is_published = True
            ▼
      [ Authorized ] ◄──────────────────────────────────────────────┐
            │                                                       │ reinstate_authorization
            ├──────────────────────► [ Suspended ] ─────────────────┘
            │  suspend_authorization  (Grievance, disciplinary,
            │                          ethics complaint)
            │
            ├──────────────────────► [ Expired ]
            │  annual_license_expiry  (expires_at reached without renewal)
            │
            ▼ revoke_authorization
       [ Revoked ]
      (Permanent strike-off by KMPDC/KCPA/KPA board)
```

---

### 1.3 State Transition Matrix: Professional Application & Authorization

| Current State | Event Trigger | Next State | Authorized Actor | Guard Conditions / Invariants | Side Effects & Notifications |
|---|---|---|---|---|---|
| `draft` | `submit_application` | `submitted` | Practitioner | Profile exists; category requires licensing check; at least 1 document uploaded if `requires_licensing == True`. | Application locked against practitioner edits; email notification to verifier pool. |
| `submitted` | `claim_review` | `under_review` | `credential_verifier` | Verifier ID != Applicant User ID. | Status set to `under_review`; lock timestamp updated. |
| `under_review` | `request_resubmission` | `resubmission_requested` | `credential_verifier` | Non-empty deficiency notes provided. | Email alert sent to practitioner requesting updated documents. |
| `resubmission_requested` | `resubmit_documents` | `under_review` | Practitioner | New `credential_documents` uploaded. | Verifier notified; review timer resumed. |
| `under_review` | `reject_application` | `rejected` | `credential_verifier` | Explicit statutory rejection reason provided. | `application_reviews` row logged; practitioner notified; profile remains unpublished. |
| `under_review` | `approve_application` | `approved` | `credential_verifier` | Every attached credential has `verification_status == 'verified'`. | `application_reviews` row logged with `review_status = 'approved'`. |
| `approved` | `issue_authorization` | `authorized` | `credential_verifier` | `expires_at > now()`; `expires_at <= MIN(credential.expiry_date)`. | `professional_authorizations` created; `professional_profiles.is_published = True`; public directory listing active. |
| `authorized` | `suspend_authorization`| `suspended` | `platform_admin` or `compliance_officer` | Justification logged in `administrative_actions`. | `professional_profiles.is_published = False`; calendar bookings frozen; **`users.account_status` remains `active`**. |
| `authorized` | `annual_license_expiry`| `expired` | System Automated Worker | `now() >= expires_at`. | `professional_profiles.is_published = False`; notice sent to renew license; user account preserved. |
| `suspended` | `reinstate_authorization`| `authorized` | `compliance_officer` | Disciplinary clearance confirmed; valid credentials verified. | `professional_profiles.is_published = True`; booking engine unlocked. |
| `authorized` / `suspended` | `revoke_authorization` | `revoked` | `compliance_officer` | Regulatory board official strike-off order. | Profile permanently unverified; future applications barred. |

---

### 1.4 Regulatory Registry Verification Protocols

For every credential attached to an application (`professional_credentials`), a `credential_verifier` must perform and document verification against the issuing authority.

#### Verification Protocol Checklist
1. **Direct Registry Query**:
   - Query the online register of KMPDC, KPA, or KCPA using the license/registration number.
   - Confirm practitioner's legal name, registration number, and current status (*Active / In Good Standing*).
2. **Document Forensic Check**:
   - Verify that the uploaded document in `credential_documents` matches the registration details.
   - Inspect SHA-256 hash integrity and verify tamper-proof R2 storage reference.
3. **Validity Window Reconciliation**:
   - Set `professional_authorizations.expires_at` to the earliest expiration date among the verified practicing licenses.
   - Configure `credential_verifications.recheck_required_at` to 30 days prior to license expiry to trigger automated renewal warnings.
4. **Mandatory Verification Audit Logging**:
   - Insert row into `credential_verifications` recording:
     - `verified_by_user_id`: Acting verifier.
     - `verification_method`: `registry_lookup`, `direct_board_inquiry`, or `notarized_document`.
     - `verification_status`: `verified` or `rejected`.
     - `notes`: Specific reference codes or board confirmation identifiers.
     - `recheck_required_at`: Scheduled re-verification date.

---

### 1.5 Decoupled Credential Suspension Architecture

A fundamental architectural requirement of PsychHub is the decoupling of professional practice authorization from user account identity.

#### Invariant Definition
```
Suspension of Professional Practice != Termination of Human Identity
```

When a practitioner's authorization is suspended (due to a pending ethics inquiry, complaints investigation, or expired annual license):
1. **Targeted Revocation**:
   - `professional_authorizations.authorization_status` becomes `'suspended'` or `'expired'`.
   - `professional_profiles.is_published` is toggled to `False`.
   - The practitioner is immediately removed from the public therapist directory and client search results.
   - Group D's booking engine rejects new appointment requests.
2. **Preservation of User Account**:
   - `users.account_status` strictly remains `'active'`.
   - The user retains uninterrupted login access to:
     - Enrolled courses and learning materials as a student.
     - Personal therapy appointments as a client receiving care.
     - Historical billing and tax statements.
3. **Database Test Invariant (Phase 5 E2E Baseline)**:
   As asserted in `test_workflow_02_professional_verification.py:215`:
   ```python
   assert authorization.authorization_status == "expired"
   assert profile.is_published is False
   assert user.account_status == "active", "User account must remain active for learning and client activities!"
   ```

---

## 2. Programme Curriculum Moderation & Takedown Workflows

### 2.1 Multi-Entity Moderation Architecture
PsychHub hosts community and professional-authored educational content, including multi-module mental health programmes, individual lessons, and supplementary downloadable clinical worksheets. Content moderation applies across four distinct entity types via `moderation_cases`:
- `programme`: Full multi-module course curriculum.
- `lesson`: Individual video/audio/text instructional unit.
- `resource`: Attached downloadable asset (PDF guide, audio meditation).
- `profile`: Professional or creator biography and public profile text.

---

### 2.2 Content Moderation State Machine

```
                   [ Pending Review ]
                           │
                           │ claim_case / assign_moderator
                           ▼
                    [ Under Review ]
                           │
       ┌───────────────────┼───────────────────┬───────────────────┐
       │                   │                   │                   │
       ▼ approve_flag      ▼ issue_warning     ▼ reject_curriculum ▼ unpublish_content
 [ Approved / Cleared ] [ Warning Issued ]     [ Rejected ]   [ Suspended / Removed ]
 (Flag dismissed,       (Content remains       (Pre-publication (Content removed from
  content kept live)     live; creator warned)  curriculum       marketplace; curriculum
                                                returned to      hierarchy preserved)
                                                draft)
```

---

### 2.3 State Transition Matrix: Content Moderation

| Current State | Action Trigger | Next State | Target Content Impact | Side Effects & Audit Trails |
|---|---|---|---|---|
| `pending_review` | `claim_case` | `under_review` | None | Moderator assigned; case locked for review. |
| `under_review` | `approve` | `approved` | Content remains live (`publication_status = 'published'`). | Flag dismissed; `moderation_actions` logged with justification. |
| `under_review` | `warn` | `approved` | Content remains live; warning flag attached to creator. | Notification sent to creator with compliance deadline; `moderation_actions` logged. |
| `under_review` | `reject` | `rejected` | For pre-pub: returned to `draft`. | Pre-publication approval denied; itemized remediation list sent to creator. |
| `under_review` | `unpublish` | `removed` | `programmes.publication_status = 'suspended'`. Removed from marketplace directory. | `publication_history` logged; **curriculum hierarchy completely preserved**. |
| `removed` | `reinstate` | `approved` | `programmes.publication_status = 'published'`. Restored to marketplace directory. | Remediation validated; `publication_history` logged; creator notified. |

---

### 2.4 Curriculum Hierarchy Preservation on Moderation Takedown

When content moderation suspends or unpublishes an offending programme, the operation is strictly non-destructive.

#### Invariant: Zero Hard-Deletion of Curriculum Structures
```
Marketplace Suspension == Visibility Demotion (NOT Data Erasure)
```

When `ModerationAction(action_type='unpublish')` executes on a `Programme`:
1. **Public Catalog Exclusion**:
   - `programmes.publication_status` transitions from `'published'` to `'suspended'`.
   - The programme slug is hidden from search indexes, catalog recommendations, and new student checkouts.
2. **Curriculum Entity Integrity**:
   - All child `programme_modules` records remain intact with their exact `display_order`.
   - All child `module_lessons` records remain intact with their media references and lesson bodies.
   - All child `lesson_resources` records remain intact.
3. **Learner Continuity & Legal Audit**:
   - Students who previously purchased and enrolled in the programme maintain read access to completed lessons and certificates.
   - The creator can review the exact state of the curriculum to address moderator feedback.
   - In the event of a copyright dispute or clinical safety inquiry, the platform retains complete forensic evidence of what was published.
4. **Database Test Invariant (Phase 5 E2E Baseline)**:
   As asserted in `test_workflow_03_programme_hierarchy.py:237`:
   ```python
   # Course is unpublished by moderation
   programme.publication_status = "suspended"
   session.commit()

   # Verify curriculum integrity is preserved
   reloaded_prog = session.get(Programme, programme.id)
   assert reloaded_prog.publication_status == "suspended"
   assert len(reloaded_prog.modules) == 1, "Curriculum modules must remain preserved during moderation suspension!"
   assert len(reloaded_prog.modules[0].lessons) == 1, "Lessons must remain preserved during moderation suspension!"
   ```

---

## 3. Operational API Schemas & Contracts

```python
"""Pydantic v2 schemas for Professional Vetting and Content Moderation."""

from __future__ import annotations
from datetime import datetime, date
from uuid import UUID
from typing import Optional, List, Literal
from pydantic import BaseModel, Field

# ============================================================================
# Professional Vetting Schemas
# ============================================================================

class CredentialVerificationRequest(BaseModel):
    verification_method: Literal["registry_lookup", "direct_board_inquiry", "notarized_document"] = Field(
        ..., description="Verification mechanism utilized by verifier."
    )
    verification_status: Literal["verified", "rejected"] = Field(
        ..., description="Verification outcome against statutory board."
    )
    notes: str = Field(
        ..., min_length=10, max_length=2000, description="Registry confirmation code and findings."
    )
    recheck_required_at: Optional[date] = Field(
        None, description="Scheduled annual license recheck date."
    )

class ProfessionalAuthorizationIssueRequest(BaseModel):
    expires_at: datetime = Field(
        ..., description="Authorization validity expiration timestamp (UTC)."
    )
    restrictions: Optional[str] = Field(
        None, max_length=1000, description="Practice restrictions (e.g., 'Adult counseling only')."
    )
    reason: str = Field(
        ..., min_length=10, max_length=1000, description="Administrative authorization grant justification."
    )

class ProfessionalSuspensionRequest(BaseModel):
    reason: str = Field(
        ..., min_length=10, max_length=2000, description="Factual justification for suspending practice."
    )
    disciplinary_reference: Optional[str] = Field(
        None, max_length=64, description="Linked complaint or board order reference."
    )
    notify_practitioner: bool = Field(
        True, description="Whether to dispatch immediate email/SMS suspension notice."
    )

class ProfessionalApplicationReviewRequest(BaseModel):
    review_status: Literal["approved", "rejected", "resubmission_requested"] = Field(
        ..., description="Vetting outcome."
    )
    notes: str = Field(
        ..., min_length=10, max_length=2000, description="Detailed feedback to applicant."
    )
    decision_reason: Optional[str] = Field(
        None, max_length=500, description="Internal compliance rationale."
    )

# ============================================================================
# Content Moderation Schemas
# ============================================================================

class ModerationCaseCreateRequest(BaseModel):
    content_type: Literal["programme", "lesson", "resource", "profile"] = Field(
        ..., description="Domain entity type flagged for moderation."
    )
    content_id: UUID = Field(
        ..., description="UUID of the flagged content entity."
    )
    reason: str = Field(
        ..., min_length=10, max_length=2000, description="Factual explanation of alleged violation."
    )

class ModerationActionExecuteRequest(BaseModel):
    action_type: Literal["approve", "reject", "unpublish", "warn", "escalate"] = Field(
        ..., description="Moderation action verb."
    )
    reason: str = Field(
        ..., min_length=10, max_length=2000, description="Documented operational justification."
    )
    curriculum_remediation_required: bool = Field(
        False, description="Flag indicating whether creator must edit lessons before resubmission."
    )

class ModerationCaseResponse(BaseModel):
    id: UUID
    case_reference: str
    content_type: Literal["programme", "lesson", "resource", "profile"]
    content_id: UUID
    reason: str
    status: Literal["pending_review", "under_review", "approved", "rejected", "removed"]
    created_at: datetime
    updated_at: datetime
```

---

## 4. Verification & Invalidation Conditions

### 4.1 Verification Commands
```powershell
# Verify Professional Vetting & Decoupled Account Lifecycles
& "database/venv/Scripts/pytest.exe" database/tests/e2e/test_workflow_02_professional_verification.py -v

# Verify Programme Hierarchy Preservation on Moderation Suspension
& "database/venv/Scripts/pytest.exe" database/tests/e2e/test_workflow_03_programme_hierarchy.py -v
```

### 4.2 Invalidation Conditions
1. Terminating a practitioner's underlying user account (`users.account_status = 'deactivated'`) when their professional authorization expires or is suspended.
2. Issuing practice authorization where `expires_at` exceeds the earliest attached credential expiration date without verification.
3. Hard-deleting `programme_modules`, `module_lessons`, or `lesson_resources` from the database upon moderation takedown.
4. Allowing a user without the `credential_verifier` role to execute credential verification or issue practice authorizations.
