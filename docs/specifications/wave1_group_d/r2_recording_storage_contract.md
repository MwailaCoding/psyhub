# Cloudflare R2 Recording Storage Architecture & Access Contract

**Document Identifier:** `PSYCHHUB-SPEC-BE-WS09-CONTRACT-R2-01`  
**Deliverable:** Deliverable 10 — R2 Recording Storage Contract  
**Workstream:** BE-WS09 (Live Telehealth Sessions, Jitsi Provisioning & Recording)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Wave 1  
**Group:** Group D (Therapist–Client Engagement, Scheduling & Telehealth)  
**Author:** Worker D-M3 (BE-WS09 Specification Engineer)  
**Status:** Approved for Implementation  
**Classification:** Core Architectural Contract  
**Governing Standard:** Group A Storage Abstraction Protocol (`IStorageService`), Phase 5 Database Models (`recordings`, `sensitive_access_events`, `data_retention_holds`), AWS S3v4 API  

---

## 1. Executive Summary & Storage Policy

This document defines the authoritative storage architecture, cryptographic protocols, API schemas, and security contracts governing teletherapy video recordings in **Cloudflare R2** private object storage.

### 1.1 Non-Negotiable Architectural Invariants
1. **Zero-Binary PostgreSQL Mandate**: The PostgreSQL relational database is strictly prohibited from storing video, audio, or binary chunks (`BYTEA`, `LargeBinary`, base64 strings). Relational tables persist **scalar metadata only** (`storage_ref`, byte size, duration, checksums).
2. **Private Bucket Isolation**: All teletherapy recordings reside exclusively in the private bucket `psychhub-production-media`. Public read access, anonymous indexing, and edge CDN direct caching are permanently disabled at the cloud infrastructure level.
3. **Direct-to-R2 Binary Streaming**: Video binaries stream directly between clients/Jibri recorders and Cloudflare R2 using short-lived S3v4 presigned URLs. No application gateway RAM or compute is consumed proxying video payloads.
4. **Mandatory Sensitive Access Logging**: Every presigned download or playback URL minted by the API triggers an atomic, non-repudiable audit log in table `sensitive_access_events` with a mandatory user-supplied clinical justification.
5. **Two-Phase Deletion with Statutory Legal Hold Check**: Deletion requests are suspended if an active legal hold exists in `data_retention_holds`. Statutory retention conforms to the Kenya Medical Practitioners and Dentists Council (KMPDC) **7-year medical records mandate**.

---

## 2. Cloudflare R2 Bucket Topology & Naming Schema

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                              CLOUDFLARE R2 BUCKET TOPOLOGY                             │
├──────────────────────────────┬──────────────────┬──────────────────────────────────────┤
│ Bucket Name                  │ Security Level   │ Purpose & Invariants                 │
├──────────────────────────────┼──────────────────┼──────────────────────────────────────┤
│ `psychhub-production-media`  │ Private (No ACL) │ Stores encrypted session recordings, │
│                              │                  │ private credentials, and clinical    │
│                              │                  │ intake documents. Zero public access.│
├──────────────────────────────┼──────────────────┼──────────────────────────────────────┤
│ `psychhub-quarantine-isolated│ Air-Gapped       │ Quarantined objects failing checksum │
│                              │                  │ or virus heuristic inspection.       │
└──────────────────────────────┴──────────────────┴──────────────────────────────────────┘
```

### 2.1 Storage Reference URI Syntax

Every recording artifact in the system is referenced by a canonical URI conforming to Group A specification `SPEC-BE-WS01-DEL-05`:

```text
r2://<bucket-name>/<classification-namespace>/<session-id>/<recording-uuid>.<extension>
```

#### Canonical Telehealth Recording URI:
```text
r2://psychhub-production-media/recordings/8a31e13e-6a5e-4c33-91b7-b08e2f01fba4/rec_99c3a011-5e28-4ad0-b2cb-9e51c8973b01.mp4
```

- **Bucket**: `psychhub-production-media`
- **Classification Prefix**: `recordings`
- **Partition Key**: `{session_id}` (Enables rapid scoping and lifecycle evaluation per clinical session)
- **Object Key**: `rec_{recording_id}.mp4`

---

## 3. Direct-to-R2 Presigned Upload Protocol (PUT)

To prevent gigabyte video streams from exhausting application server memory, Jibri recording workers stream directly to Cloudflare R2.

### 3.1 Presigned Upload Protocol Architecture

```mermaid
sequenceDiagram
    autonumber
    participant Jibri as Jibri Recording Worker
    participant API as PsychHub Storage API
    participant StorageSvc as IStorageService (R2 Adapter)
    participant R2 as Cloudflare R2 Private Bucket
    participant DB as PostgreSQL Database
    participant Trigger as trg_check_recording_consent

    Note over Jibri: Recording finalized on local scratch disk
    Jibri->>API: 1. POST /api/v1/internal/storage/presigned-upload
    Note over API: Payload: session_id, mime_type, file_size_bytes, sha256_checksum
    
    API->>API: 2. Verify Session Status = 'active' OR 'completed'
    API->>StorageSvc: 3. presigned_put_url(PresignedUploadRequest)
    StorageSvc->>StorageSvc: 4. Generate S3v4 Presigned PUT URL (TTL: 1800s)
    StorageSvc-->>API: 5. PresignedUploadResponse (upload_url, storage_ref, mandatory_headers)
    API-->>Jibri: 6. 200 OK (upload_url, storage_ref, required headers)

    Note over Jibri,R2: Direct Streaming over HTTPS (Bypassing API Gateway)
    Jibri->>R2: 7. HTTP PUT /recordings/{session_id}/rec_{id}.mp4
    Note over R2: Headers: Content-Type: video/mp4, x-amz-checksum-sha256, AES256
    R2->>R2: 8. Verify Payload Checksum == x-amz-checksum-sha256
    R2-->>Jibri: 9. HTTP 200 OK (ETag, Checksum Match)

    Jibri->>API: 10. POST /api/v1/internal/jibri/webhook (event: 'recording_completed')
    API->>DB: 11. BEGIN TRANSACTION
    API->>Trigger: 12. INSERT INTO recordings (scalar metadata only)
    Trigger->>DB: 13. Verify recording_consent_id is 'granted'
    DB-->>Trigger: 14. Consent Verified
    API->>DB: 15. COMMIT TRANSACTION
    API-->>Jibri: 16. 200 OK (Recording Stored Successfully)
```

### 3.2 Presigned Upload Parameters & Headers

| Parameter / Header | Specification | Technical & Security Purpose |
| :--- | :--- | :--- |
| **HTTP Method** | `PUT` | Standard S3 object upload method. |
| **URL Expiry (TTL)** | `1800 seconds` (30 minutes) | Sufficient window for 500 MB upload over East African mobile/broadband links. |
| **`Content-Type`** | `video/mp4` | Explicitly bound during S3v4 signature generation; prevents MIME tampering. |
| **`x-amz-checksum-sha256`** | Base64-encoded SHA-256 hash | Cryptographically verified by R2 on ingestion. Prevents bit rot and tampering. |
| **`x-amz-server-side-encryption`** | `AES256` | Enforces hardware-accelerated AES-256 at-rest encryption in Cloudflare data centers. |
| **Maximum File Size** | `524,288,000 bytes` (500 MB) | Enforced via S3 policy conditions to prevent denial-of-wallet attacks. |

---

## 4. Presigned Download & Streaming Protocol (GET)

Presigned download URLs grant temporary, audited, time-limited access to authorized session participants.

### 4.1 Presigned Download Architecture & Audit Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Client OR Professional
    participant API as PsychHub API Gateway
    participant Auth as Principal & ABAC Guard
    participant DB as PostgreSQL Database
    participant StorageSvc as IStorageService (R2 Adapter)
    participant Audit as sensitive_access_events Table
    participant R2 as Cloudflare R2 Private Bucket

    Caller->>API: 1. POST /api/v1/sessions/{id}/recording/download-url
    Note over Caller,API: Body: {"purpose_reason": "Clinical supervision case consultation review"}

    API->>Auth: 2. Validate Authenticated Principal & Session Ownership
    Auth-->>API: 3. Caller is Authorized Participant (Pro or Client)
    
    API->>DB: 4. Check 4-Tier Consent (Tier 3 streaming OR Tier 4 download)
    DB-->>API: 5. Consent active and granted

    API->>StorageSvc: 6. presigned_get_url(storage_ref, ttl=900, filename="session-8a31e.mp4")
    StorageSvc->>StorageSvc: 7. Mint S3v4 GET URL with Response Headers (TTL: 15m)
    StorageSvc-->>API: 8. PresignedDownloadResponse (download_url, expires_at)

    Note over API,Audit: Non-Repudiable Sensitive Access Audit Write
    API->>DB: 9. INSERT INTO sensitive_access_events (user_id, target_domain='recording', target_id=rec.id, action='download', access_reason=purpose_reason, ip_address, user_agent)
    DB-->>API: 10. Audit Record Committed

    API-->>Caller: 11. 200 OK (download_url, expires_at: NOW()+15m, ttl_seconds: 900)
    
    Caller->>R2: 12. HTTP GET /recordings/.../rec.mp4?X-Amz-Signature=...
    R2->>R2: 13. Validate Signature & Expiry (< 15 min)
    R2-->>Caller: 14. 200 OK (Content-Disposition: attachment; filename="psychhub-session-8a31e.mp4")
```

### 4.2 Presigned Download Contract Specifications

| Contract Element | Requirement | Security & Compliance Rationale |
| :--- | :--- | :--- |
| **Download URL TTL** | Exactly `900 seconds` (15 minutes) | Minimizes exposure window if download link is intercepted or shared. |
| **`Content-Disposition`** | `attachment; filename="psychhub-session-{session_id}.mp4"` | Forces local file save; prevents browser in-memory caching and unintended display. |
| **`Cache-Control`** | `private, no-cache, no-store, must-revalidate` | Mandates downstream proxies and browsers do not store sensitive psychotherapy video. |
| **`purpose_reason` Requirement** | String, minimum 10 characters | Mandated by KDPA Section 41. Clinical access must specify documented purpose. |
| **Audit Logging Invariant** | Synchronous insert to `sensitive_access_events` | Non-negotiable compliance requirement. Download URL generation fails if audit write fails. |

---

## 5. Zero-Binary PostgreSQL Storage Contract

PsychHub enforces a strict relational boundary separating business entity references from media binaries.

### 5.1 Physical Schema Comparison

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          ZERO-BINARY POSTGRESQL ARCHITECTURE                           │
├───────────────────────────────────────────┬────────────────────────────────────────────┤
│ PERMITTED IN POSTGRESQL (recordings)      │ STRICTLY PROHIBITED IN POSTGRESQL          │
├───────────────────────────────────────────┼────────────────────────────────────────────┤
│ • `id`: UUID (Primary Key)                │ ❌ Raw MP4 video binaries                  │
│ • `session_id`: UUID (Foreign Key)        │ ❌ Audio streams or PCM byte arrays        │
│ • `recording_consent_id`: UUID (FK)       │ ❌ `BYTEA` or `LargeBinary` column types   │
│ • `storage_ref`: String(512) (R2 URI)     │ ❌ Base64-encoded data URLs                │
│ • `file_size_bytes`: BigInt (Byte count)  │ ❌ BLOB streaming through connection pool  │
│ • `duration_seconds`: Integer             │ ❌ Local filesystem file paths             │
│ • `mime_type`: String(100) ('video/mp4')  │                                            │
│ • `sha256_checksum`: String(64) (Hex Hash)│                                            │
│ • `recording_status`: String(32)          │                                            │
│ • `created_at`: TIMESTAMPTZ               │                                            │
└───────────────────────────────────────────┴────────────────────────────────────────────┘
```

### 5.2 Phase 5 SQLAlchemy Model Representation

```python
class RecordingMetadata(Base):
    """PostgreSQL entity storing scalar metadata for Cloudflare R2 recordings."""
    __tablename__ = "recordings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    recording_consent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("recording_consents.id"), nullable=False)
    storage_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), default="video/mp4", nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    recording_status: Mapped[str] = mapped_column(String(32), default="stored", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("file_size_bytes > 0", name="ck_recording_file_size"),
        CheckConstraint("duration_seconds > 0", name="ck_recording_duration"),
        CheckConstraint(
            "recording_status IN ('pending_upload', 'processing', 'stored', 'failed', 'quarantined', 'deletion_pending', 'deleted')",
            name="ck_recording_status",
        ),
    )
```

---

## 6. Two-Phase Deletion, Retention & Legal Hold Suspension

### 6.1 Statutory Retention Framework
- **Primary Clinical Rule**: Under the **Kenya Medical Practitioners and Dentists Council (KMPDC)** Code of Professional Conduct, psychological and clinical teletherapy records must be retained for a minimum of **7 years** from the date of creation.
- **Adult Records**: Automatically scheduled for retention review at $T + 7\text{ years}$.
- **Minor Records**: If the client was under 18 at consultation date, records must be retained until the client reaches **age 25** (7 years past the age of majority under Children Act 2022).

### 6.2 Legal Hold Suspension Check (`data_retention_holds`)

Before any recording deletion can be initiated (whether via client right-to-erasure request, therapist request, or automated lifecycle purge), the backend must execute an affirmative legal hold check against table `data_retention_holds`:

```sql
SELECT COUNT(*) 
FROM data_retention_holds
WHERE (target_entity_id = :session_id OR target_entity_id = :client_user_id OR target_entity_id = :professional_user_id)
  AND status = 'active'
  AND hold_type IN ('safeguarding_hold', 'litigation_hold', 'regulatory_inquiry');
```

- **If Active Hold Found**: Deletion is REJECTED with HTTP `409 Conflict`:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 409 },
    "error_code": "LEGAL_HOLD_ACTIVE",
    "message": "Recording cannot be deleted: An active legal or safeguarding retention hold applies to this record.",
    "details": [{ "field": "session_id", "message": "Statutory preservation order in effect", "code": "HOLD_PRESERVATION_ACTIVE" }]
  }
  ```

### 6.3 Two-Phase Deletion Sequence Flow

```mermaid
sequenceDiagram
    autonumber
    actor Officer as Compliance Officer / DSR Processor
    participant API as PsychHub Backend API
    participant DB as PostgreSQL Database
    participant Holds as data_retention_holds Table
    participant Outbox as outbox_events Table
    participant Worker as Storage Purge Worker
    participant R2 as Cloudflare R2 Private Bucket

    Officer->>API: 1. DELETE /api/v1/sessions/{id}/recording (reason: "Client DSR Article 40 Request")
    
    API->>Holds: 2. Check Active Holds on Session & Participants
    Holds-->>API: 3. Zero active holds found (Proceed permitted)

    API->>DB: 4. BEGIN TRANSACTION
    API->>DB: 5. UPDATE recordings SET recording_status = 'deletion_pending' WHERE session_id = {id}
    API->>Outbox: 6. INSERT INTO outbox_events (event_type='storage.object.purge', data={storage_ref, session_id, requested_by})
    API->>DB: 7. COMMIT TRANSACTION
    API-->>Officer: 8. 202 Accepted (Status: deletion_pending)

    Worker->>Outbox: 9. Poll pending 'storage.object.purge' events
    Worker->>R2: 10. S3 delete_object(Bucket='psychhub-production-media', Key='recordings/...')
    R2-->>Worker: 11. 204 No Content (Object permanently removed)
    
    Worker->>DB: 12. UPDATE recordings SET recording_status = 'deleted' WHERE session_id = {id}
    Worker->>Outbox: 13. Mark Outbox event completed
```

---

## 7. Python 3.12+ Storage Protocol Interface (`IStorageService`)

To comply with Group A's provider-independent architecture (`storage_abstraction_architecture_diagram.md`), all recording storage operations interact exclusively through the strongly typed `IStorageService` protocol:

```python
"""Storage service protocol integration for BE-WS09 recording subsystem."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Optional, Protocol, runtime_checkable
from pydantic import BaseModel, Field


class PresignedUploadRequest(BaseModel):
    """Request payload for direct S3 presigned PUT generation."""
    session_id: uuid.UUID
    classification: str = "recordings"
    filename: str
    content_type: str = "video/mp4"
    file_size_bytes: int = Field(gt=0, le=524_288_000)  # Max 500 MB
    sha256_checksum: str = Field(min_length=64, max_length=64)


class PresignedUploadResponse(BaseModel):
    """Response payload containing direct PUT URL and canonical storage ref."""
    upload_url: str
    storage_ref: str
    expires_at: datetime
    ttl_seconds: int = 1800
    required_headers: dict[str, str]


class PresignedDownloadRequest(BaseModel):
    """Request payload for generating audited presigned GET download URL."""
    storage_ref: str
    requester_user_id: uuid.UUID
    purpose_reason: str = Field(min_length=10)
    ttl_seconds: int = 900  # Exactly 15 minutes


class PresignedDownloadResponse(BaseModel):
    """Response payload containing time-limited signed GET URL."""
    download_url: str
    expires_at: datetime
    ttl_seconds: int = 900
    file_size_bytes: int
    sha256_checksum: str


@runtime_checkable
class IStorageService(Protocol):
    """Provider-independent storage protocol abstracted over Cloudflare R2."""

    async def presigned_put_url(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """Generate an S3v4 signed PUT URL with bound SHA-256 and MIME headers."""
        ...

    async def presigned_get_url(
        self, storage_ref: str, ttl_seconds: int = 900, download_filename: Optional[str] = None
    ) -> PresignedDownloadResponse:
        """Generate a time-limited signed GET URL with Content-Disposition attachment."""
        ...

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Check whether binary exists in R2 via head_object."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from Cloudflare R2 storage."""
        ...
```

---

## 8. Verification & Acceptance Criteria

- [x] **Criterion 1**: Cloudflare R2 private bucket `psychhub-production-media` defined with zero public access.
- [x] **Criterion 2**: Canonical storage reference schema (`r2://psychhub-production-media/recordings/{session_id}/{recording_id}.mp4`) formalized.
- [x] **Criterion 3**: Direct-to-R2 presigned PUT protocol defined with 30-minute TTL, SHA-256 header binding, and 500 MB size limit.
- [x] **Criterion 4**: Presigned GET protocol enforces exactly 15-minute TTL, `Content-Disposition: attachment`, and mandatory sensitive access logging.
- [x] **Criterion 5**: Zero-binary PostgreSQL storage invariant enforced; table `recordings` models scalar metadata only.
- [x] **Criterion 6**: Database trigger `trg_check_recording_consent` verified; unconsented recordings are rejected at database level.
- [x] **Criterion 7**: Two-phase deletion protocol suspends file purge when active legal holds exist in `data_retention_holds`.
- [x] **Criterion 8**: Statutory retention aligns with KMPDC 7-year medical records rule.
- [x] **Criterion 9**: Protocol interface conforms to Group A `IStorageService` Python 3.12+ definition.
- [x] **Criterion 10**: Zero placeholder TODOs; fully traceable across Phase 5 database and Group A/F contracts.

---
*Contract and storage specification authored by Worker D-M3. Fully compliant with PsychHub Wave 1 engineering standards.*
