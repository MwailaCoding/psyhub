# BE-WS13: Sensitive Access Logging & Clinical Redaction Specification

**Document Reference**: `docs/specifications/wave1_group_f/09_Sensitive_Access_Logging_Specification.md`  
**Workstream**: BE-WS13 (Communication & Operational Shared Services) / Governance Domain  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Governance, Audit & Security)  
**Author**: Specialist Engineering Drafter (Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T16:00:00Z  
**Governing Baselines**: Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py:588-604`, PostgreSQL Security Hardening `roles.sql`, Kenya Data Protection Act 2019 (Sec. 29, 30, 44), Kenya Medical Practitioners and Dentists Act (Cap 253), Health Records and Information Managers Act 2016.

---

## 1. Executive Summary & Regulatory Framework

### 1.1 Executive Summary
In a mental healthcare ecosystem, access to confidential clinical data, patient intake forms, session video recordings, and child safeguarding cases represents the highest tier of security and privacy risk. Unlike routine platform telemetry, accesses to these data assets must be tracked at the granular record level, requiring explicit justification from the accessor before disclosure.

The Sensitive Access Logging Specification defines a dedicated, synchronous audit mechanism grounded in the Phase 5 `sensitive_access_events` table. It establishes strict operational boundaries governing four sensitive data domains: **Safeguarding**, **Clinical Intake**, **Telehealth Recordings**, and **Professional Credential Documents**. 

Crucially, this specification enforces the **Mandatory Redaction Boundary**: while the actor, active role, specific resource ID, timestamp, and mandatory clinical/administrative justification are comprehensively recorded, the confidential payload itself (e.g., patient symptom responses, safeguarding narratives, raw identity credentials, or Cloudflare R2 presigned streaming tokens) is **strictly excluded** from logging. This ensures that the access audit trail itself never becomes a vector for clinical confidentiality breaches or data exfiltration.

### 1.2 Statutory & Ethical Mandates
1. **Kenya Data Protection Act 2019 (Section 44)**: Data concerning health, mental health, or sexual orientation is classified as "sensitive personal data." Processing requires heightened security measures and verifiable accountability.
2. **KMPDC Code of Professional Conduct & Ethics (Rule 15)**: Medical practitioners and clinical administrative staff owe an inviolable duty of professional confidentiality to patients. Breaches of patient record secrecy incur professional deregistration.
3. **Kenya Children Act 2022 (Section 21)**: The identity and records of children subject to protection or safeguarding proceedings are confidential; unauthorized disclosure or leakage into administrative logs constitutes an offense.
4. **Data Minimization Principle**: Logging systems must record only the metadata necessary to achieve security auditing, strictly forbidding unnecessary retention of protected health information (PHI).

---

## 2. Protected Sensitive Data Domains

The table `sensitive_access_events` enforces a strict check constraint (`ck_sensitive_data_domain`) restricting target domains to four enumerated domains:

```sql
CheckConstraint(
    "target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')",
    name="ck_sensitive_data_domain"
)
```

```
                                  ┌──────────────────────────────────────────────┐
                                  │          Protected Data Domains              │
                                  └──────────────────────┬───────────────────────┘
                                                         │
             ┌───────────────────────┬───────────────────┴───────────────────┬───────────────────────┐
             │                       │                                       │                       │
             ▼                       ▼                                       ▼                       ▼
┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐ ┌─────────────────────────┐
│     1. Safeguarding     │ │    2. Clinical Intake   │ │  3. Telehealth Recording│ │ 4. Credential Document  │
├─────────────────────────┤ ├─────────────────────────┤ ├─────────────────────────┤ ├─────────────────────────┤
│ - Safeguarding Cases    │ │ - Intake Submissions    │ │ - Video Meeting Sessions│ │ - National ID / Passport│
│ - Evidence Files (R2)   │ │ - Psychiatric History   │ │ - Presigned Playback URLs│ │ - Degree Certificates  │
│ - Contemporaneous Notes │ │ - Trauma / Risk Screens │ │ - Telehealth Transcripts│ │ - Professional Licenses  │
└─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘ └─────────────────────────┘
```

### 2.1 Domain 1: Safeguarding (`safeguarding`)
- **Underlying Entities**: `safeguarding_cases`, `safeguarding_evidence`, `safeguarding_events`.
- **Protected Content**: Child abuse allegations, self-harm crisis details, emergency contact interventions, evidence files in Cloudflare R2 (photos, audio notes, witness statements).
- **Authorized Roles**: `safeguarding_lead`, assigned `safeguarding_officer`. (All other administrative and support roles are blocked by PostgreSQL RLS).
- **Trigger Operations**:
  - `read`: Viewing case details or reading investigator notes.
  - `download`: Requesting an R2 presigned download URL for evidence assets.
  - `export`: Compiling a case dossier for statutory emergency referral (Kenyan Police Service / Child Protection Services).

### 2.2 Domain 2: Clinical Intake (`intake`)
- **Underlying Entities**: `intake_submissions`, `intake_responses`, `intake_questions`.
- **Protected Content**: Standardized mental health intake questionnaires, PHQ-9 (Depression) scores, GAD-7 (Anxiety) scores, trauma history, suicidal ideation screens.
- **Authorized Roles**: The client themselves, their assigned licensed professional (`client_professional_relationships`).
- **Trigger Operations**:
  - `read`: Therapist reviewing client intake responses prior to or during a therapy session.
  - `download`: Generating a clinical summary PDF for the client's medical file.
  - `export`: Transferring clinical intake records to a designated supervisor or referral clinician.

### 2.3 Domain 3: Telehealth Session Recordings (`recording`)
- **Underlying Entities**: `recordings`, `recording_consents`, `video_meetings`.
- **Protected Content**: Cloudflare R2 audio/video recordings of live therapy sessions, session transcriptions, and cryptographic playback signatures.
- **Authorized Roles**: The client participant, the treating professional, or an authorized clinical supervisor.
- **Trigger Operations**:
  - `read`: Viewing session recording metadata, duration, and consent status.
  - `download`: Requesting a short-lived (maximum 15-minute) presigned R2 playback or download URL.
  - `delete`: Clinical practitioner or client triggering manual recording deletion prior to the 90-day retention window.

### 2.4 Domain 4: Credential Documents (`credential_document`)
- **Underlying Entities**: `credential_documents`, `professional_credentials`.
- **Protected Content**: Scanned copies of Kenyan National Identity Cards, Passports, University Degree Certificates, and Statutory Practicing Licenses (KPA/KMPDC/KCPA).
- **Authorized Roles**: `credential_verifier`, `compliance_officer`.
- **Trigger Operations**:
  - `read`: Inspecting document metadata during the professional vetting workflow.
  - `download`: Retrieving the private R2 document artifact for regulatory board verification.

---

## 3. Database Schema Mapping: `sensitive_access_events`

Physical table defined in `psychhub_db.models.audit.SensitiveAccessEvent` and created in Alembic migration `031e6e8c762e_initial_schema.py` (lines 588–604).

| Column Name | PostgreSQL Type | Nullable | Default | Constraints & Indexes | Description & Audit Purpose |
|---|---|---|---|---|---|
| `id` | `UUID` | No | `uuid.uuid4` | `pk_sensitive_access_events` | Primary key identifier (UUID v4). |
| `accessor_user_id` | `UUID` | No | — | FK -> `users.id`, Index (`ix_sensitive_access_accessor` col 1) | Authenticated user accessing the protected resource. |
| `accessor_role` | `VARCHAR(64)` | No | — | — | Active operational role assumed during access. |
| `target_data_domain` | `VARCHAR(32)` | No | — | Check: `IN ('safeguarding', 'intake', 'recording', 'credential_document')`, Index (`ix_sensitive_access_target` col 1) | Strict domain taxonomy boundary. |
| `target_record_id` | `UUID` | No | — | Index (`ix_sensitive_access_target` col 2) | Specific primary key of the accessed clinical or evidence entity. |
| `access_reason` | `TEXT` | No | — | — | Mandatory plain-text operational/clinical justification. |
| `action_type` | `VARCHAR(32)` | No | `'read'` | Check: `IN ('read', 'download', 'export', 'delete')` | Nature of access operation performed. |
| `ip_address` | `VARCHAR(45)` | No | — | — | Client IPv4 or IPv6 address. |
| `accessed_at` | `TIMESTAMPTZ` | No | `now()` | Index (`ix_sensitive_access_accessor` col 2) | Exact UTC timestamp of sensitive access. |

---

## 4. Mandatory Boundary: Clinical Redaction & Payload Filtering

### 4.1 The Redaction Invariant
**Strict Invariant**: A sensitive access logging entry records *who* accessed *what* sensitive entity, *when*, from *where*, and for *what stated reason*. Under no circumstances may the log record *contain* the sensitive clinical data itself.

### 4.2 Comprehensive Sanitization Matrix

| Data Item / Attribute | Included in `sensitive_access_events`? | Permitted in General `audit_events`? | Enforcement Rule |
|---|---|---|---|
| Accessor User ID & Role | **YES (Mandatory)** | **YES (Mandatory)** | Unambiguous attribution to authenticated identity. |
| Target Record ID (UUID) | **YES (Mandatory)** | **YES (Resource ID)** | Unambiguous entity pointer. |
| Stated Access Reason | **YES (Mandatory)** | Optional in metadata | Verifiable operational justification. |
| Client Psychiatric Symptoms / Answers | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Scrubbed before logging; never captured in database. |
| Clinical Trauma / Risk Severity Scores | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | High-risk medical data; violating Section 44 DPA 2019. |
| Child Safeguarding Narrative Details | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Safeguarding isolation; prevents cross-staff exposure. |
| National ID / Passport Image Binaries | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Kept solely in encrypted R2 storage; never in DB logs. |
| Cloudflare R2 Presigned URLs | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Presigned query parameters grant direct file download; strictly stripped to bare object key. |
| User Passwords / API Auth Tokens | **STRICTLY PROHIBITED** | **STRICTLY PROHIBITED** | Zero credential exposure standard. |

### 4.3 Presigned URL Sanitization Protocol
When a practitioner or investigator requests a presigned Cloudflare R2 URL to view evidence or stream a recording:
1. The application generates the temporary presigned URL:
   `https://r2.psychhub.local/safeguarding/case-8812/evidence-44.pdf?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=...&X-Amz-Signature=...`
2. Before recording the access event, the sanitization filter executes:
   ```python
   def sanitize_storage_reference(url_or_ref: str) -> str:
       """Strip presigned authentication tokens from storage references."""
       if "?" in url_or_ref:
           return url_or_ref.split("?")[0]
       return url_or_ref
   ```
3. Only the bare canonical storage path (`safeguarding/case-8812/evidence-44.pdf`) or its target UUID is stored in audit records.

---

## 5. Justification Enforcement & Interception Workflows

### 5.1 Mandatory Access Reason Requirement
To eliminate casual or unauthorized browsing of sensitive files, every API endpoint exposing sensitive data domains requires the caller to provide an explicit, non-empty `access_reason` parameter (minimum 10 characters).

Requests lacking an `access_reason` or providing trivial placeholders (e.g., "test", "viewing", "asdf") are rejected with HTTP `422 Unprocessable Entity`.

### 5.2 FastAPI Interceptor / Dependency Implementation Pattern

```python
from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from psychhub_db.models.audit import SensitiveAccessEvent

class SensitiveAccessContext(BaseModel):
    target_data_domain: Literal["safeguarding", "intake", "recording", "credential_document"]
    target_record_id: UUID
    access_reason: str = Field(..., min_length=10, max_length=500, description="Mandatory operational justification")
    action_type: Literal["read", "download", "export", "delete"] = "read"

async def log_sensitive_access(
    request: Request,
    db: AsyncSession,
    accessor_user_id: UUID,
    accessor_role: str,
    context: SensitiveAccessContext,
) -> SensitiveAccessEvent:
    """
    Synchronously records a sensitive access event in the database.
    Executed within the active transaction before returning sensitive data.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    
    event = SensitiveAccessEvent(
        accessor_user_id=accessor_user_id,
        accessor_role=accessor_role,
        target_data_domain=context.target_data_domain,
        target_record_id=context.target_record_id,
        access_reason=context.access_reason.strip(),
        action_type=context.action_type,
        ip_address=client_ip,
        accessed_at=datetime.now(timezone.utc)
    )
    db.add(event)
    await db.flush()  # Persist event before returning sensitive content
    return event
```

---

## 6. Synchronous Logging Guarantee vs. Data Leakage

### 6.1 The "No Unlogged Read" Invariant
A primary failure mode in compliance architectures is reading data successfully while the logging mechanism fails asynchronously (e.g., background queue failure or network disconnect), resulting in an unaudited disclosure.

**PsychHub Rule**: Logging to `sensitive_access_events` MUST be executed **synchronously** within the database transaction prior to releasing sensitive data. If the insert into `sensitive_access_events` encounters an error, the database transaction is immediately aborted and rolled back. The client receives an HTTP `500 Internal Server Error`, and no sensitive clinical data is transmitted over the wire.

---

## 7. Anomaly Detection & Telemetry Heuristics

To satisfy Section 30 of the Kenya DPA 2019 (Data Protection by Design and Default), the platform implements automated security heuristics scanning `sensitive_access_events` continuously.

```
       ┌────────────────────────────────────────────────────────┐
       │             PostgreSQL: sensitive_access_events        │
       └───────────────────────────┬────────────────────────────┘
                                   │
                                   ▼
       ┌────────────────────────────────────────────────────────┐
       │          Automated Anomaly Detection Worker            │
       │               (Scheduled every 15 minutes)             │
       └───────────────────────────┬────────────────────────────┘
                                   │
       ├───────────────────────────┼───────────────────────────┐
       ▼                           ▼                           ▼
┌──────────────┐            ┌──────────────┐            ┌──────────────┐
│ Heuristic 1  │            │ Heuristic 2  │            │ Heuristic 3  │
│ Bulk Velocity│            │ Off-Hours    │            │ Unassigned   │
│ (>20 in 1 hr)│            │ Access Audit │            │ Relationship │
└──────┬───────┘            └──────┬───────┘            └──────┬───────┘
       │                           │                           │
       └───────────────────────────┼───────────────────────────┘
                                   │
                                   ▼ [Breach Threshold Exceeded]
       ┌────────────────────────────────────────────────────────┐
       │             Security Alert & Audit Action              │
       │ - High-priority alert to Compliance & Security Officers│
       │ - Temporary token rate-limiting on offending accessor  │
       │ - Record generated in administrative_actions / audit   │
       └────────────────────────────────────────────────────────┘
```

### 7.1 Heuristic 1: Rapid Bulk Access (Velocity Threshold)
- **Rule**: If a single `accessor_user_id` logs $> 20$ distinct `sensitive_access_events` within any rolling 60-minute window.
- **Threat Mitigated**: Data scraping, mass exfiltration of client records by compromised staff credentials.
- **Action**: Alert triggered to Compliance Lead; automatic throttling of sensitive download requests.

### 7.2 Heuristic 2: Off-Hours Clinical Access
- **Rule**: Access to clinical intake responses or recordings between 22:00 and 05:00 East Africa Time (EAT), unless the clinician has an active live session booked in `sessions` during that window.
- **Threat Mitigated**: Unauthorized after-hours snooping into high-profile clients.
- **Action**: Event flagged with `anomaly_flag = "off_hours_access"`; flagged in the weekly compliance review digest.

### 7.3 Heuristic 3: Cross-Case / Unassigned Access Probing
- **Rule**: Any attempt by a staff member to access safeguarding cases or clinical records where no active assignment (`safeguarding_assignments`) or relationship (`client_professional_relationships`) exists.
- **Outcome**: The database RLS policy or service guard blocks access (`403 Forbidden` / 0 rows). The failed attempt is logged in `audit_events` with `outcome = 'denied'`. If $\ge 3$ denied attempts occur within 15 minutes, the staff account is flagged for immediate review.

---

## 8. Query & Operational Reporting APIs

FastAPI Router Prefix: `/api/v1/governance/sensitive-access`  
Authorization: Restricted exclusively to `compliance_officer`.

### 8.1 Endpoints

1. **`GET /api/v1/governance/sensitive-access`**:
   - Query Parameters: `accessor_user_id`, `target_data_domain`, `target_record_id`, `action_type`, `from_date`, `to_date`, `page`, `page_size`.
   - Returns paginated list of sensitive access events.
2. **`GET /api/v1/governance/sensitive-access/user/{user_id}/dossier`**:
   - Generates a full audit trail of all staff members who have accessed records belonging to a specific client (essential for responding to DSR Access Requests under Kenya DPA 2019 Sec. 40).
3. **`GET /api/v1/governance/sensitive-access/anomalies`**:
   - Lists access events flagged by automated anomaly heuristics.

---

## 9. Shared Pydantic Contract: `SensitiveAccessEventEnvelope`

```python
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field

class SensitiveAccessEventEnvelope(BaseModel):
    """Shared Contract: BE-WS13-SENSITIVE-ACCESS-01.
    Published for cross-group event tracing and security audits.
    """
    id: UUID = Field(..., description="Unique event identifier")
    accessor_user_id: UUID = Field(..., description="Acting user identifier")
    accessor_role: str = Field(..., max_length=64, description="Role context of accessor")
    target_data_domain: Literal["safeguarding", "intake", "recording", "credential_document"] = Field(
        ..., description="Standardized sensitive data domain"
    )
    target_record_id: UUID = Field(..., description="Primary key of accessed resource")
    access_reason: str = Field(..., min_length=10, description="Mandatory operational justification")
    action_type: Literal["read", "download", "export", "delete"] = Field("read")
    ip_address: str = Field(..., max_length=45, description="Client IPv4 or IPv6 address")
    accessed_at: datetime = Field(..., description="UTC timestamp of access")

    model_config = {"frozen": True}
```

---

## 10. Testing Scenarios & Acceptance Criteria

1. **Test Scenario 1: Mandatory Justification Validation**:
   - Call endpoint requesting clinical intake without `access_reason`. Confirm response HTTP `422 Unprocessable Entity`.
   - Provide `access_reason="Valid clinical intake assessment for scheduled consultation"`. Confirm HTTP `200 OK` and verify record in `sensitive_access_events`.
2. **Test Scenario 2: Synchronous Logging Atomicity**:
   - Simulate database failure during sensitive access insertion. Confirm clinical endpoint raises HTTP `500` and does NOT return patient data.
3. **Test Scenario 3: Presigned URL Token Exclusion**:
   - Request presigned download for safeguarding evidence.
   - Inspect database: assert `access_reason` is logged, and assert that no AWS/R2 signature tokens or secrets exist in the audit record.
4. **Test Scenario 4: Velocity Anomaly Trigger**:
   - Simulate 25 consecutive accesses by a single compliance officer within 10 minutes.
   - Run anomaly detection worker; verify that an alert is generated and logged in `administrative_actions`.
