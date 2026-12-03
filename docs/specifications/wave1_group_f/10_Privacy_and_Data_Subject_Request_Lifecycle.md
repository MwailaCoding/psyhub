# BE-WS12/13: Privacy Notices & Data Subject Request (DSR) Lifecycle Specification

**Document Reference**: `docs/specifications/wave1_group_f/10_Privacy_and_Data_Subject_Request_Lifecycle.md`  
**Workstream**: BE-WS12 (Administration) & BE-WS13 (Operational Shared Services) / Governance Domain  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Governance, Privacy & Regulatory Compliance)  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:15:00Z  
**Governing Baselines**: Kenya Data Protection Act 2019 (Part IV, Sections 25–40), Kenya Data Protection (General) Regulations 2021 (Reg. 11), EU General Data Protection Regulation (GDPR Articles 12–21), Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py:121-130, 325-341, 476-486, 703-713`.

---

## 1. Executive Summary & Regulatory Governance

### 1.1 Executive Summary
Operating as a digital mental healthcare and e-learning marketplace in Kenya and the broader East African community, PsychHub processes sensitive personal health data, professional credentials, and financial transactions. To ensure legal compliance and build patient trust, the platform must uphold data subject rights while balancing statutory clinical retention obligations.

This specification establishes two interconnected operational architectures:
1. **Privacy Notice Versioning & Consent Interception**: A deterministic versioning system for statutory privacy policies (`privacy_notice_versions`) and immutable client acceptance tracking (`privacy_acknowledgements`). An automated middleware gate intercepts authenticated traffic when a new privacy notice is activated, requiring explicit re-acknowledgement before further application access is permitted.
2. **Data Subject Request (DSR) State Machine**: A statutory workflow engine governing requests for **Access**, **Erasure**, **Rectification**, **Restriction**, and **Portability** under Section 40 of the Kenya Data Protection Act (DPA) 2019 and Article 12(3) of the GDPR. It enforces an automated **30-day statutory countdown**, mandatory two-factor identity verification, chronological event timeline recording (`data_subject_request_events`), and a lawful pseudonymization workflow that reconciles erasure requests with non-negotiable statutory medical and tax retention rules.

### 1.2 Statutory Compliance Benchmarks
- **Kenya Data Protection Act 2019 (Section 40)**: A data subject has the right to access, rectify, or request deletion of personal data. The data controller must act on requests without undue delay and at the latest within **30 days**.
- **Kenya Data Protection (General) Regulations 2021 (Regulation 11)**: Prescribes that a request for erasure or rectification must be communicated and finalized within **30 days** of receipt.
- **GDPR Article 12(3)**: Mandates provision of information without undue delay and at the latest within **one month** of receipt of the request.
- **Statutory Retention Precedence**: Both the Kenya DPA (Sec. 40(2)) and GDPR (Art. 17(3)) explicitly state that the right to erasure is **not absolute** and does NOT apply where data retention is required for compliance with a legal obligation (such as medical record laws or tax reporting).

---

## 2. Privacy Notices & Acknowledgements Lifecycle

### 2.1 Database Schema Mapping

#### Table 1: `privacy_notice_versions`
*Physical Definition*: `psychhub_db.models.audit.PrivacyNoticeVersion` (Alembic line 121)

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Indexes | Description |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_privacy_notice_versions` | Unique version ID (UUID v4). |
| `version_label` | `VARCHAR(32)` | No | — | Unique (`uq_privacy_notice_versions_version_label`) | Human-readable version string (e.g., `v1.0-2026-01`, `v2.0-2026-11`). |
| `content` | `TEXT` | No | — | — | Complete statutory markdown text of the privacy policy. |
| `effective_date` | `TIMESTAMPTZ` | No | — | — | Statutory date and time from which this policy binds users. |
| `is_active` | `BOOLEAN` | No | `True` | — | Flag indicating whether this version is the currently binding version. |
| `created_at` | `TIMESTAMPTZ` | No | `now()` | — | UTC creation timestamp. |

#### Table 2: `privacy_acknowledgements`
*Physical Definition*: `psychhub_db.models.audit.PrivacyAcknowledgement` (Alembic line 476)

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Indexes | Description |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_privacy_acknowledgements` | Unique acknowledgement record ID. |
| `user_id` | `UUID` | No | — | FK -> `users.id` ON DELETE CASCADE | Data subject who acknowledged the policy. |
| `notice_version_id` | `UUID` | No | — | FK -> `privacy_notice_versions.id` | Target privacy notice version. |
| `acknowledged_at` | `TIMESTAMPTZ` | No | `now()` | — | Exact UTC timestamp of explicit user acceptance. |
| `ip_address` | `VARCHAR(45)` | No | — | — | Client IPv4 or IPv6 address at moment of acceptance. |

*Unique Constraint*: `uq_privacy_ack_user_version` on `(user_id, notice_version_id)`. Prevents duplicate acknowledgement records.

### 2.2 Operational Lifecycle of Privacy Notices

```
[ Compliance Officer drafts new policy ]
                    │
                    ▼
[ POST /api/v1/governance/privacy-notices/versions ] ──> Status: Inactive (Draft)
                    │
                    ▼ [ Review & Legal Sign-off ]
[ POST /api/v1/governance/privacy-notices/versions/{id}/activate ]
                    │
                    ├─ Set prior active version is_active = False
                    ├─ Set selected version is_active = True
                    ├─ Emit audit event: privacy.notice.activated
                    │
                    ▼
[ Active Version Cut-over Event ]
                    │
                    ▼
[ API Middleware Interception Active ]
  Any authenticated request where User lacks acknowledgement for active version:
  ──> Returns HTTP 403 Forbidden
  ──> Error Code: PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED
                    │
                    ▼ [ User Accepts Policy in UI ]
[ POST /api/v1/governance/privacy-notices/acknowledge ]
                    │
                    ├─ INSERT INTO privacy_acknowledgements
                    └─ Immediate Unblock: Full API access restored
```

### 2.3 Middleware Interception Implementation Pattern

The application authentication dependency performs an atomic acknowledgement check:

```python
from fastapi import HTTPException, status
from sqlalchemy import select
from psychhub_db.models.audit import PrivacyNoticeVersion, PrivacyAcknowledgement

async def verify_privacy_acknowledgement_gate(db: AsyncSession, current_user_id: UUID) -> None:
    """
    Middleware dependency that enforces mandatory privacy notice re-acknowledgement.
    Rejects requests with 403 Forbidden if user has not acknowledged the active notice.
    """
    # 1. Fetch current active notice ID (cached in Redis in production)
    stmt_active = select(PrivacyNoticeVersion.id).where(PrivacyNoticeVersion.is_active == True)
    active_notice_id = await db.scalar(stmt_active)
    
    if not active_notice_id:
        return  # No active notice configured; bypass gate

    # 2. Check if user has acknowledged this active notice
    stmt_ack = select(PrivacyAcknowledgement.id).where(
        PrivacyAcknowledgement.user_id == current_user_id,
        PrivacyAcknowledgement.notice_version_id == active_notice_id
    )
    ack_exists = await db.scalar(stmt_ack)
    
    if not ack_exists:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED",
                "message": "A new statutory privacy policy has been enacted. You must review and acknowledge this notice to continue.",
                "active_notice_id": str(active_notice_id)
            }
        )
```

---

## 3. Data Subject Request (DSR) State Machine

### 3.1 Database Schema Mapping

#### Table 3: `data_subject_requests`
*Physical Definition*: `psychhub_db.models.audit.DataSubjectRequest` (Alembic line 325)

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Indexes | Description |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_data_subject_requests` | Unique request identifier (UUID v4). |
| `request_reference`| `VARCHAR(32)` | No | — | Unique (`uq_data_subject_requests_request_reference`) | Public tracking code (`DSR-YYYYMMDD-XXXX`). |
| `user_id` | `UUID` | No | — | FK -> `users.id`, Index (`ix_dsr_user_status` col 1) | Data subject exercising statutory rights. |
| `request_type` | `VARCHAR(32)` | No | — | Check: `IN ('access', 'erasure', 'rectification', 'restriction', 'portability')` | Specific DSR category. |
| `status` | `VARCHAR(32)` | No | `'received'` | Check: `IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')` | Current lifecycle state. |
| `rejection_reason` | `TEXT` | Yes | — | — | Mandatory statutory rationale if rejected. |
| `deadline_date` | `DATE` | No | — | — | Exact statutory resolution deadline (`requested_at + 30 days`). |
| `requested_at` | `TIMESTAMPTZ` | No | `now()` | — | Exact UTC timestamp of submission. |
| `completed_at` | `TIMESTAMPTZ` | Yes | — | — | Timestamp of resolution or formal rejection. |

#### Table 4: `data_subject_request_events`
*Physical Definition*: `psychhub_db.models.audit.DataSubjectRequestEvent` (Alembic line 703)

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Indexes | Description |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_data_subject_request_events` | Timeline entry ID. |
| `request_id` | `UUID` | No | — | FK -> `data_subject_requests.id` ON DELETE CASCADE | Associated DSR. |
| `actor_user_id` | `UUID` | No | — | FK -> `users.id` | Acting user (Data Subject, Compliance Officer, or System). |
| `event_type` | `VARCHAR(64)` | No | — | — | Action taxonomy (e.g. `identity_challenge_issued`, `hold_check_passed`). |
| `notes` | `TEXT` | No | — | — | Detailed narrative notes or diagnostic records. |
| `occurred_at` | `TIMESTAMPTZ` | No | `now()` | — | UTC timestamp of event entry. |

### 3.2 Formal State Transition System

```
                  ┌────────────────────────────────────────────────────────┐
                  │                 User Submits DSR Request               │
                  └───────────────────────────┬────────────────────────────┘
                                              │
                                              ▼
                                 ┌─────────────────────────┐
                                 │        received         │
                                 └────────────┬────────────┘
                                              │ [INITIATE_IDENTITY_VERIFICATION]
                                              ▼
                                 ┌─────────────────────────┐
                                 │   verifying_identity    │
                                 └──────┬───────────┬──────┘
                                        │           │
       [IDENTITY_CONFIRMED]             │           │ [VERIFICATION_FAILED_OR_TIMEOUT]
       (Valid OTP / Government ID Match)│           │
                                        ▼           ▼
                         ┌───────────────────┐ ┌──────────┐
                         │    in_progress    │ │ rejected │
                         └─────────┬─────────┘ └──────────┘
                                   │                ▲
            ┌──────────────────────┴──────────┐     │
            │ [ACTIVE_HOLD_DETECTED]          │     │
            │ (Active DataRetentionHold)      ├─────┤
            ├─────────────────────────────────┤     │ [STATUTORY_REJECTION]
            │ [STATUTORY_RETENTION_MANDATE]   │     │ (Erasure refused;
            │ (KMPDC / Tax Retention Active)  ├─────┘  clinical/tax retained)
            │                                 │
            │ [FULFILLMENT_EXECUTED]          │
            │ (Access Pack / Pseudonymized)   │
            ▼                                 │
     ┌─────────────┐                          │
     │  completed  │ ◄────────────────────────┘
     └─────────────┘
```

### 3.3 State Transition Matrix

| Current State | Event / Trigger | Target State | Guards & Preconditions | System Actions & Side-Effects |
|---|---|---|---|---|
| *None* | `SUBMIT_DSR` | `received` | Authenticated user or verified legal proxy. | Set `deadline_date = today + 30 days`. Generate unique reference `DSR-YYYYMMDD-XXXX`. Emit timeline event `request_received`. |
| `received` | `INITIATE_IDENTITY_CHALLENGE` | `verifying_identity` | Request format valid. | Dispatch step-up two-factor authentication challenge (email OTP or SMS token). Emit timeline event `challenge_dispatched`. |
| `verifying_identity` | `VERIFY_TOKEN_SUCCESS` | `in_progress` | OTP token matches and not expired ($\le 15$ min). | Mark identity verified. Assign case to compliance queue. Emit timeline event `identity_verified`. |
| `verifying_identity` | `VERIFY_TOKEN_FAILED` | `rejected` | 3 incorrect attempts or 72-hour challenge expiry. | Set `rejection_reason = "Identity verification challenge failed or timed out."`. Set `completed_at = now()`. Emit `request_rejected`. |
| `in_progress` | `ACTIVE_HOLD_DETECTED` | `rejected` | For `erasure`: Active `DataRetentionHold` exists for target `user_id`. | **MANDATORY INVARIANT**: Erasure rejected immediately. Set `rejection_reason = "Erasure blocked by active legal/safeguarding retention hold."`. Set `completed_at = now()`. |
| `in_progress` | `STATUTORY_EXCEPTION_APPLIED` | `rejected` / `completed` (Partial) | Clinical or financial records within statutory retention windows. | Refuse deletion of medical/financial records. For account data: proceed to lawful pseudonymization. Set `rejection_reason` explaining statutory laws. |
| `in_progress` | `FULFILL_ACCESS` | `completed` | Request type is `access` or `portability`. | Generate password-protected ZIP archive containing machine-readable JSON files. Emit `DataLifecycleEvent`. Set `completed_at = now()`. |
| `in_progress` | `FULFILL_ERASURE` | `completed` | Request type is `erasure`; 0 active holds. | Apply lawful pseudonymization to profile and account. Purge eligible telemetry and R2 video recordings. Emit `DataLifecycleEvent`. Set `completed_at = now()`. |
| `in_progress` | `FULFILL_RECTIFICATION` | `completed` | Request type is `rectification`; valid proof provided. | Update target non-clinical profile fields. Record diff in audit trail. Set `completed_at = now()`. |

---

## 4. Operational Workflows for Specific Request Types

### 4.1 Right to Access (Subject Access Request — SAR)
1. **Scope**: All personal data processed by PsychHub concerning the data subject across all domains (Identity, Bookings, Enrolments, Payments, Communications).
2. **Export Bundle Generation**:
   - Background worker compiles data into structured JSON files:
     - `profile.json`: Account details, contact info, status history.
     - `bookings.json`: Appointment history, practitioner names, timestamps.
     - `enrolments.json`: Enrolled programmes, progress milestones, resource completions.
     - `payments.json`: Invoices, receipts, M-Pesa transaction references.
     - `privacy.json`: Privacy notice acknowledgements and consent records.
     - `access_log.json`: List of staff members who accessed client records (from `sensitive_access_events`).
3. **Delivery**: The bundle is encrypted with an AES-256 key provided to the user via out-of-band SMS, made available via a temporary 48-hour download link.

### 4.2 Right to Data Portability
- Identical to Right to Access, but strictly formats all data into standard, machine-readable, schema-validated JSON files conforming to RFC 8259, allowing the client to transition their history to another healthcare provider.

### 4.3 Right to Rectification
1. **User Profile**: Direct updates allowed for phone, address, emergency contact.
2. **Clinical Records**: Medical and psychiatric notes recorded by practitioners **cannot be retroactively altered** (which would constitute falsification of medical records). Rectification of clinical data is achieved by appending a contemporaneous practitioner addendum explaining the correction, preserving original clinical entries.

### 4.4 Right to Erasure ("Right to be Forgotten") & Pseudonymization Protocol
When a client requests erasure, PsychHub executes a rigorous, legally harmonized pseudonymization procedure:

```
[ User Requests Erasure ]
           │
           ▼
[ Step 1: Active Hold Audit ] ──(Active Hold Exists)──► REJECT IMMEDIATELY (Hold Invariant)
           │ (No Active Holds)
           ▼
[ Step 2: Statutory Retention Audit ]
  - Clinical Records (KMPDC / Health Records Act): 7-10 Year Mandate
  - Financial Ledger (Tax Procedures Act): 5-7 Year Mandate
  - Telehealth Video Recordings (Default): 90-Day Policy
           │
           ▼
[ Step 3: Lawful Account Pseudonymization ]
  1. users.email = "deleted_<uuid>@anonymized.psychhub.local"
  2. users.phone = NULL
  3. users.password_hash = "PURGED_BY_DSR_<uuid>"
  4. users.account_status = 'deactivated'
  5. user_profiles: Scrub first_name, last_name, avatar_url, bio, address
  6. auth_sessions: Revoke all active sessions (is_revoked = True)
           │
           ▼
[ Step 4: Asset Purge ]
  - Direct deletion of private Telehealth Video Recordings in Cloudflare R2
  - recordings.recording_status = 'purged'
           │
           ▼
[ Step 5: Ledger & Clinical Preservation ]
  - Financial transactions preserved for KRA tax audit (foreign keys point to anonymized UUID)
  - Clinical intake preserved in encrypted cold storage for KMPDC legal window
           │
           ▼
[ Step 6: Audit & Close ]
  - Record DataLifecycleEvent(lifecycle_action='anonymized')
  - DSR status = 'completed'
```

---

## 5. 30-Day Statutory Resolution Timeline & Alert Countdown

Under Kenya DPA 2019 Section 40 and GDPR Article 12(3), the statutory deadline is strictly computed as 30 calendar days from receipt:

$$\text{deadline\_date} = \text{requested\_at.date()} + 30\text{ days}$$

### 5.1 Automated SLA Countdown Monitoring
An automated background task (`dsr_sla_monitor`) evaluates open DSRs daily:

```python
from datetime import date
from sqlalchemy import select
from psychhub_db.models.audit import DataSubjectRequest

async def evaluate_dsr_statutory_deadlines(db: AsyncSession) -> None:
    """Daily evaluation of 30-day statutory deadlines for active DSRs."""
    today = date.today()
    stmt = select(DataSubjectRequest).where(
        DataSubjectRequest.status.in_(["received", "verifying_identity", "in_progress"])
    )
    open_requests = (await db.scalars(stmt)).all()
    
    for dsr in open_requests:
        days_remaining = (dsr.deadline_date - today).days
        
        if days_remaining <= 0:
            # Statutory breach! Escalate to Data Protection Officer & Chief Legal Officer
            await trigger_dsr_breach_alert(dsr, days_remaining)
        elif days_remaining <= 5:
            # Critical urgency alert
            await trigger_dsr_sla_warning(dsr, days_remaining, priority="URGENT")
        elif days_remaining <= 14:
            # Half-way reminder
            await trigger_dsr_sla_warning(dsr, days_remaining, priority="MEDIUM")
```

---

## 6. API Endpoints Specification

FastAPI Router Prefix: `/api/v1/governance/dsr`

1. **`POST /api/v1/governance/dsr/requests`** (Client):
   - Submits DSR request (`request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')`).
   - Computes `deadline_date = today + 30 days`. Returns tracking reference `DSR-YYYYMMDD-XXXX`.
2. **`GET /api/v1/governance/dsr/requests/me`** (Client):
   - Returns all DSRs submitted by authenticated user and current status.
3. **`POST /api/v1/governance/dsr/requests/{id}/verify-identity`** (Client):
   - Submits step-up 2FA token to complete verification. Transitions status to `in_progress`.
4. **`GET /api/v1/governance/dsr/requests`** (Staff: `compliance_officer`):
   - Search/filter DSRs by status, deadline urgency, user ID, or request reference.
5. **`POST /api/v1/governance/dsr/requests/{id}/process-erasure`** (Staff: `compliance_officer`):
   - Evaluates active retention holds. If active hold exists, returns HTTP `409 Conflict` and rejects request. Otherwise, triggers account pseudonymization.
6. **`POST /api/v1/governance/dsr/requests/{id}/events`** (Staff: `compliance_officer`):
   - Appends chronological note to `data_subject_request_events`.

---

## 7. Shared Event Contracts

### 7.1 `DSRStatusChangedEvent` (Domain Event)

```python
from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID
from pydantic import BaseModel, Field

class DSRStatusChangedEvent(BaseModel):
    """Shared Contract: BE-WS12-DSR-STATUS-01.
    Published when a Data Subject Request transitions states.
    """
    request_id: UUID = Field(..., description="DSR Unique Identifier")
    request_reference: str = Field(..., description="Human-readable reference code")
    user_id: UUID = Field(..., description="Data Subject User UUID")
    request_type: Literal["access", "erasure", "rectification", "restriction", "portability"]
    previous_status: Optional[str]
    new_status: Literal["received", "verifying_identity", "in_progress", "completed", "rejected"]
    deadline_date: date = Field(..., description="30-day statutory resolution deadline")
    rejection_reason: Optional[str] = None
    actor_user_id: UUID = Field(..., description="Actor who initiated status transition")
    occurred_at: datetime = Field(..., description="UTC timestamp of state change")

    model_config = {"frozen": True}
```

---

## 8. Testing Scenarios & Verification Methods

1. **Test Scenario 1: Privacy Notice Middleware Interception**:
   - Create new privacy version `v2.0` and mark active.
   - Execute authenticated API request as client. Verify HTTP `403 Forbidden` with `PRIVACY_NOTICE_ACKNOWLEDGEMENT_REQUIRED`.
   - Submit acknowledgement via `POST /api/v1/governance/privacy-notices/acknowledge`. Verify HTTP `200 OK`.
   - Re-execute original API request. Verify success (HTTP `200 OK`).
2. **Test Scenario 2: 30-Day Statutory Deadline Calculation**:
   - Submit DSR on `2026-11-10`. Verify `deadline_date` is exactly `2026-12-10`.
3. **Test Scenario 3: Identity Verification Timeout**:
   - Submit DSR. Wait 72 hours without submitting step-up OTP.
   - Run verification sweep worker; assert DSR transitions to `status = 'rejected'` with `rejection_reason = "Identity verification challenge failed or timed out."`.
4. **Test Scenario 4: Active Legal Hold Blocks Erasure**:
   - Place active `data_retention_holds` row on test user.
   - Submit erasure DSR and attempt processing. Assert operation is blocked and transitions to `status = 'rejected'`. Assert clinical and user data remain intact.
5. **Test Scenario 5: Lawful Pseudonymization Execution**:
   - Submit erasure DSR for user with 0 active holds. Execute fulfillment.
   - Query `users`: verify email formatted as `deleted_<uuid>@anonymized.psychhub.local` and `account_status = 'deactivated'`.
   - Verify financial obligations and ledger entries remain intact with zero broken foreign keys.
