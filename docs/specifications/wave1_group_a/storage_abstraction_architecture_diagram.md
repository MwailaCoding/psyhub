# PsychHub Phase 6 Wave 1 Group A: Storage Abstraction Architecture & Cloudflare R2 Specification

**Document Identifier:** `SPEC-BE-WS01-DEL-05`  
**Document Version:** `1.0.0`  
**Classification:** Internal Technical Architecture Specification  
**Governing Workstreams:** BE-WS01 (Foundation Architecture), BE-WS13 (Foundation Infrastructure)  
**Authoring Agents:** Agent A04 (Storage Architecture & Cloudflare R2), Agent A00 (Foundation Architect)  
**Target Consumers:** Group A Core, Group B (Identity & Access), Group C (Marketplace & Learning), Group D (Engagements & Bookings), Group E (Finance & Payments), Group F (Administration, Operations & Governance)  
**Canonical Package:** `app.core.storage` / `psychhub-db>=0.1.0`  
**Status:** Approved Engineering Specification  

---

## Executive Summary & System-Wide Topology

This specification establishes the authoritative Cloudflare R2 Storage Abstraction Architecture for the PsychHub backend platform. As a digital mental health and wellness platform handling professional medical licenses, sensitive clinical intake assessments, psychotherapy session recordings, and safeguarding evidence, PsychHub enforces strict data segregation, least-privilege access control, and regulatory compliance (Kenya Data Protection Act 2019, KMPDC, and GDPR principles).

The core architectural foundation is built on three immutable invariants:
1. **Strict Zero-Binary PostgreSQL Constraint**: PostgreSQL operates exclusively as a relational metadata store (`storage_ref`, `sha256_checksum`, `mime_type`, `file_size_bytes`, `uploaded_by_user_id`). Application databases NEVER store binary blobs (`BYTEA`), eliminating database bloat, vacuum degradation, backup bottlenecks, and memory saturation.
2. **Direct Client-to-R2 Data Path**: All binary transfers (both uploads and downloads) flow directly between the client (web browser, mobile application, or recording agent) and Cloudflare R2 via time-bounded, cryptographically signed S3-compatible URLs. The FastAPI monolith handles only authentication, policy authorization, checksum validation, and metadata persistence, completely bypassing backend memory and thread pool limits.
3. **Provider-Agnostic Storage Protocol (`IStorageService`)**: All domain modules interact exclusively with a typed Python 3.12+ Protocol interface. Cloudflare R2 serves as the primary implementation (leveraging zero-egress fee economics and global S3-compatible Edge infrastructure), while the system retains full modular independence to swap backends (e.g., AWS S3, MinIO for air-gapped or local testing) without modifying domain business logic.

```mermaid
graph TB
    subgraph Client_Tier["Client & Ingestion Tier"]
        Browser["Client Web App (Next.js)"]
        Mobile["Client Mobile App (React Native)"]
        Jibri["Jitsi Recording Ingestion Agent (Jibri)"]
    end

    subgraph FastAPI_Monolith["FastAPI Modular Monolith (app.core.storage)"]
        StorageRouter["Storage API Endpoints<br/>(/api/v1/storage)"]
        AuthGuard["Authorization & RLS Dependency<br/>(AuthenticatedPrincipal / RBAC)"]
        StorageService["IStorageService Factory<br/>(CloudflareR2StorageService)"]
        MimeValidator["MIME & Magic Byte Policy Engine"]
        MetadataRepo["Storage Metadata Repository"]
    end

    subgraph Object_Storage_Tier["Cloudflare R2 Object Storage Infrastructure"]
        R2_Private["Production Private Bucket<br/>(psychhub-production-media)"]
        R2_Quarantine["Isolated Quarantine Bucket<br/>(psychhub-quarantine-isolated)"]
        R2_Public["Public Edge CDN Cache<br/>(media.psychhub.co.ke)"]
    end

    subgraph Relational_Metadata_Tier["PostgreSQL 18 Database Baseline (psychhub_db)"]
        PG_Meta["Metadata Tables (Zero-Binary)<br/>- credential_documents<br/>- safeguarding_evidence<br/>- recordings & recording_consents<br/>- resources & resource_attachments<br/>- storage_objects"]
        AuditLog["Audit & Sensitive Access Log<br/>- audit_events<br/>- sensitive_access_events"]
    end

    subgraph Async_Worker_Tier["Asynchronous Verification & Scan Tier"]
        Queue["ARQ Redis Queue<br/>(psychhub_jobs)"]
        ScanWorker["Virus Scanner Worker<br/>(ClamAV Daemon / Magic Bytes)"]
        PurgeWorker["Decoupled Deletion & Cleanup Worker"]
    end

    Browser -- "1. Request Presigned PUT (SHA-256, MIME, Size)" --> StorageRouter
    StorageRouter --> AuthGuard
    AuthGuard --> StorageService
    StorageService --> MimeValidator
    StorageService -- "Generate Signed PUT URL" --> R2_Private
    StorageService -- "2. Return Presigned URL + storage_ref" --> Browser
    Browser -- "3. Direct Binary PUT (with x-amz-checksum-sha256)" --> R2_Private
    Browser -- "4. Confirm Upload (POST /storage/confirm)" --> StorageRouter
    StorageRouter --> MetadataRepo
    MetadataRepo -- "5. Persist Metadata (status: pending_scan)" --> PG_Meta
    StorageRouter -- "6. Enqueue Scan Job" --> Queue
    Queue --> ScanWorker
    ScanWorker -- "7. Fetch Binary Stream & Scan" --> R2_Private
    ScanWorker -- "8a. Clean: Update status -> available" --> PG_Meta
    ScanWorker -- "8b. Infected: Move Object" --> R2_Quarantine
    ScanWorker -- "8c. Infected: Update status -> quarantined" --> PG_Meta
    ScanWorker -- "8d. Security Alert" --> AuditLog

    Browser -- "A. Request Presigned GET (storage_ref)" --> StorageRouter
    StorageRouter --> AuthGuard
    AuthGuard -- "Log Sensitive Access" --> AuditLog
    StorageRouter --> StorageService
    StorageService -- "Generate Signed GET URL (Tiered TTL)" --> R2_Private
    StorageRouter -- "B. Return Short-Lived URL" --> Browser
    Browser -- "C. Direct Binary GET Stream" --> R2_Private
    R2_Private -. "Public Cache Delivery" .-> R2_Public
    Browser -. "Public Assets Only" .-> R2_Public

    PurgeWorker -- "Async Purge (soft-deleted objects)" --> R2_Private
```

---

## Submodule 5.1: Provider-Independent Storage Interface & S3-Compatible R2 Abstraction

### 1. Objective
Define an enterprise-grade, provider-independent storage interface protocol (`IStorageService`) and its concrete Cloudflare R2 implementation, abstracting AWS S3-compatible operations (presigned PUT, presigned GET, head_object, delete_object, copy_object) behind a strongly-typed Python 3.12+ contract.

### 2. Scope
- Abstract Protocol specification: `IStorageService`.
- Concrete adapter: `CloudflareR2StorageService` leveraging `aioboto3` / `botocore`.
- Storage reference URI specification (`r2://<bucket>/<namespace>/<uuid>.<ext>`).
- S3 endpoint resolution and Cloudflare account binding (`https://<account_id>.r2.cloudflarestorage.com`).
- Credentials injection via Pydantic Settings (`StorageConfig`).
- Deterministic object key generation and namespace partitioning.

### 3. Architecture
The storage subsystem adheres to the Dependency Inversion Principle. Higher-level domain modules (Groups B, C, D, E, F) depend entirely upon the `IStorageService` protocol defined in `app.core.contracts.storage`. The concrete implementation `CloudflareR2StorageService` encapsulates all S3 SDK nuances, credentials signing, botocore client session pooling, and error mapping into domain exceptions (`StorageProviderException`, `StorageObjectNotFoundError`).

```mermaid
classDiagram
    class IStorageService {
        <<Protocol>>
        +presigned_put_url(request: PresignedUploadRequest) PresignedUploadResponse
        +presigned_get_url(storage_ref: str, ttl_seconds: int, filename: Optional[str]) PresignedDownloadResponse
        +verify_object_exists(storage_ref: str) bool
        +get_object_metadata(storage_ref: str) ObjectMetadataDTO
        +delete_object(storage_ref: str) bool
        +copy_object(source_ref: str, destination_ref: str) bool
        +get_stream(storage_ref: str) AsyncIterator[bytes]
    }

    class CloudflareR2StorageService {
        -StorageConfig _config
        -AioSession _session
        -_resolve_s3_client()
        -_parse_storage_ref(storage_ref: str) Tuple[str, str]
        -_build_storage_ref(bucket: str, key: str) str
        +presigned_put_url(request: PresignedUploadRequest) PresignedUploadResponse
        +presigned_get_url(storage_ref: str, ttl_seconds: int, filename: Optional[str]) PresignedDownloadResponse
        +verify_object_exists(storage_ref: str) bool
        +get_object_metadata(storage_ref: str) ObjectMetadataDTO
        +delete_object(storage_ref: str) bool
        +copy_object(source_ref: str, destination_ref: str) bool
        +get_stream(storage_ref: str) AsyncIterator[bytes]
    }

    class MockStorageService {
        -Dict[str, bytes] _storage
        -Dict[str, dict] _metadata
        +presigned_put_url(request: PresignedUploadRequest) PresignedUploadResponse
        +presigned_get_url(storage_ref: str, ttl_seconds: int, filename: Optional[str]) PresignedDownloadResponse
        +verify_object_exists(storage_ref: str) bool
        +get_object_metadata(storage_ref: str) ObjectMetadataDTO
        +delete_object(storage_ref: str) bool
        +copy_object(source_ref: str, destination_ref: str) bool
        +get_stream(storage_ref: str) AsyncIterator[bytes]
    }

    IStorageService <|.. CloudflareR2StorageService : implements
    IStorageService <|.. MockStorageService : implements for tests
```

### 4. Components
1. **`IStorageService` Protocol**: Runtime-checkable Python Protocol defining asynchronous storage contracts.
2. **`CloudflareR2StorageService`**: Concrete production service managing boto3 S3 client lifecycle, regional endpoint formatting, signature version 4 (`s3v4`), and R2-specific header requirements.
3. **`StorageConfig`**: Strongly typed configuration container validating R2 account ID, access keys, bucket names, and public CDN domains.
4. **`StorageRefParser`**: Utility verifying and decomposing canonical URI identifiers into `(bucket, key)` tuples.
5. **`MockStorageService`**: High-fidelity in-memory testing double enabling zero-cloud local testing and CI/CD test execution.

### 5. Interfaces

#### Storage Reference Canonical URI Syntax
All objects stored across PsychHub are identified across all databases and APIs by a canonical URI:
```text
r2://<bucket-name>/<classification-namespace>/<entity-id>/<object-uuid>.<extension>
```
*Example:* `r2://psychhub-production-media/credentials/user-9b1deb4d/cred-f81d4fae-7dec-11d0-a765.pdf`

#### Typed Protocol & Schema Definitions
```python
"""Storage Service Protocol & Concrete Abstraction (app.core.storage)."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, AsyncIterator, Dict, Optional, Protocol, Tuple, runtime_checkable
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, SecretStr, field_validator


class StorageClassificationEnum(str, Enum):
    PUBLIC_RESOURCE = "public_resource"
    CREDENTIAL_DOCUMENT = "credential_document"
    CLINICAL_INTAKE = "clinical_intake"
    SAFEGUARDING_EVIDENCE = "safeguarding_evidence"
    SESSION_RECORDING = "session_recording"


class PresignedUploadRequest(BaseModel):
    classification: StorageClassificationEnum
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str = Field(pattern=r"^[a-zA-Z0-9!#$&^_.+-]+/[a-zA-Z0-9!#$&^_.+-]+$")
    file_size_bytes: int = Field(ge=1, le=524_288_000, description="Max 500 MB")
    sha256_checksum: str = Field(min_length=64, max_length=64, description="Hex-encoded SHA-256")
    owner_user_id: UUID
    entity_id: Optional[str] = Field(None, description="Domain entity ID (e.g., case_id, session_id)")
    retention_days: Optional[int] = Field(None, ge=1)


class PresignedUploadResponse(BaseModel):
    storage_ref: str = Field(description="Canonical URI: r2://bucket/namespace/uuid.ext")
    upload_url: str = Field(description="Presigned PUT URL")
    required_headers: Dict[str, str] = Field(description="Mandatory headers client MUST send on PUT")
    expires_at: datetime
    max_size_bytes: int


class PresignedDownloadRequest(BaseModel):
    storage_ref: str
    requester_user_id: UUID
    purpose_reason: Optional[str] = Field(None, description="Mandatory for safeguarding/clinical access")


class PresignedDownloadResponse(BaseModel):
    download_url: str
    expires_at: datetime
    content_type: str
    file_size_bytes: int


class ObjectMetadataDTO(BaseModel):
    storage_ref: str
    bucket: str
    key: str
    file_size_bytes: int
    content_type: str
    etag: str
    last_modified: datetime
    sha256_checksum: Optional[str] = None
    custom_metadata: Dict[str, str] = Field(default_factory=dict)


@runtime_checkable
class IStorageService(Protocol):
    """Provider-independent storage service protocol."""

    async def presigned_put_url(
        self, request: PresignedUploadRequest
    ) -> PresignedUploadResponse:
        """Generate a cryptographically signed PUT URL with bound checksum and MIME type."""
        ...

    async def presigned_get_url(
        self, storage_ref: str, ttl_seconds: int, download_filename: Optional[str] = None
    ) -> PresignedDownloadResponse:
        """Generate a time-limited signed GET URL for authorized downloads."""
        ...

    async def verify_object_exists(self, storage_ref: str) -> bool:
        """Check whether the binary object exists in Cloudflare R2."""
        ...

    async def get_object_metadata(self, storage_ref: str) -> ObjectMetadataDTO:
        """Retrieve object metadata (size, content type, etag, custom metadata)."""
        ...

    async def delete_object(self, storage_ref: str) -> bool:
        """Permanently delete object from storage (idempotent)."""
        ...

    async def copy_object(self, source_ref: str, destination_ref: str) -> bool:
        """Copy object across buckets or prefixes (e.g. into quarantine)."""
        ...

    async def get_stream(self, storage_ref: str) -> AsyncIterator[bytes]:
        """Stream object binary directly (for background virus scanner worker)."""
        ...
```

#### Cloudflare R2 Client Configuration & Implementation Skeleton
```python
"""Cloudflare R2 concrete implementation adapter."""
import aioboto3
from botocore.config import Config
from botocore.exceptions import ClientError


class CloudflareR2StorageService:
    def __init__(self, config: StorageConfig):
        self.config = config
        self.endpoint_url = f"https://{config.account_id}.r2.cloudflarestorage.com"
        self._session = aioboto3.Session()
        self._client_config = Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 3, "mode": "standard"},
        )

    def _get_client(self):
        return self._session.client(
            "s3",
            endpoint_url=self.endpoint_url,
            aws_access_key_id=self.config.access_key_id,
            aws_secret_access_key=self.config.secret_access_key.get_secret_value(),
            config=self._client_config,
            region_name="auto",  # Cloudflare R2 requires region_name='auto'
        )

    def _parse_storage_ref(self, storage_ref: str) -> Tuple[str, str]:
        match = re.match(r"^r2://([^/]+)/(.+)$", storage_ref)
        if not match:
            raise ValueError(f"Invalid storage_ref format: '{storage_ref}'")
        return match.group(1), match.group(2)
```

### 6. Dependencies
- Internal: `app.core.contracts.storage` (Protocol & DTOs), `app.core.config.StorageConfig`.
- External: `aioboto3>=13.0.0`, `botocore>=1.34.0`, `pydantic>=2.0.0`.

### 7. Security
- **S3v4 Signature Enforcement**: All presigned URLs require AWS Signature Version 4 with HMAC-SHA256 signing keys scoped to 15-minute or shorter authorization windows.
- **Path-Style Addressing**: R2 mandates path-style addressing (`https://<account_id>.r2.cloudflarestorage.com/<bucket>/<key>`), preventing DNS wildcard hijacking.
- **Region Invariance**: R2 operates globally; region is strictly pinned to `"auto"`.
- **Zero Public Bucket Permissions**: Default R2 bucket policies prohibit public reading, anonymous listing, and unauthorized writing.

### 8. Failure Handling
- **`StorageObjectNotFoundError`**: Raised when S3 API returns `404 NoSuchKey`.
- **`StorageProviderException`**: Wraps S3 `5xx` internal service errors, socket timeouts, and authorization failures (`403 SignatureDoesNotMatch`).
- **Connection Retry Policy**: Client sessions configured with exponential backoff (3 attempts, max delay 10s).

### 9. Testing
- `test_storage_ref_parsing`: Validates regex splitting of canonical `r2://` URIs and rejects malformed strings (`s3://`, `http://`, blank).
- `test_presigned_put_signature_generation`: Asserts signed URL contains `X-Amz-Signature`, `X-Amz-Credential`, and `X-Amz-SignedHeaders`.
- `test_mock_storage_service_parity`: Runs test suite across both `MockStorageService` and local MinIO container to ensure protocol parity.

### 10. Acceptance Criteria
- [x] Provider protocol `IStorageService` defined as a Python 3.12+ `@runtime_checkable` Protocol.
- [x] Concrete adapter connects to Cloudflare R2 via `aioboto3` using S3v4 signing and region `auto`.
- [x] Canonical URI format `r2://<bucket>/<namespace>/<key>` enforced across all storage operations.
- [x] In-memory `MockStorageService` available for unit tests without external network dependencies.

---

## Submodule 5.2: Direct Client-to-R2 Presigned Upload Workflow & Checksum Validation

### 1. Objective
Specify the direct client-to-R2 upload workflow, ensuring large file binaries (up to 500 MB) bypass FastAPI memory and process threads entirely, while guaranteeing cryptographic integrity and strict MIME validation via presigned S3 PUT constraints.

### 2. Scope
- Upload initiation endpoint: `POST /api/v1/storage/upload-url`.
- MIME type and file extension policy enforcement.
- Cryptographic binding of SHA-256 checksum (`x-amz-checksum-sha256`) to the presigned URL.
- Direct binary upload protocol from client to Cloudflare R2.
- Upload confirmation endpoint: `POST /api/v1/storage/confirm-upload`.
- Two-phase upload state orchestration: `pending_upload` -> `pending_scan`.

### 3. Architecture
Direct-to-storage architecture eliminates the server memory bottleneck. In traditional multipart uploads through the backend, a 500 MB session recording consumes 500 MB of web server RAM, starving worker threads and risking Out-Of-Memory (OOM) crashes under concurrent traffic.

With direct presigned PUT uploads:
1. Client computes client-side SHA-256 hash of the local file.
2. Client negotiates an upload ticket with FastAPI, declaring MIME type, size, and SHA-256 hash.
3. FastAPI validates domain authorization, MIME whitelists, and maximum size limits.
4. FastAPI invokes `presigned_put_url()` which includes `x-amz-checksum-sha256` and `Content-Type` in the S3 signature calculation.
5. Client sends binary data directly to Cloudflare R2 using standard HTTP `PUT`. Cloudflare R2 independently computes the SHA-256 hash of the received stream and compares it against the signed `x-amz-checksum-sha256` header. If a single bit differs, Cloudflare R2 terminates the transfer and returns HTTP `400 Bad Request` (`InvalidDigest`).
6. Client notifies FastAPI upon PUT completion. FastAPI verifies existence via S3 `HeadObject` and transitions database metadata to `pending_scan`.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client App (Browser / Agent)
    participant API as FastAPI Backend (/api/v1/storage)
    participant Auth as Auth & Policy Guard
    participant Service as IStorageService (R2 Adapter)
    participant R2 as Cloudflare R2 (S3 Gateway)
    participant DB as PostgreSQL Metadata (psychhub_db)
    participant Queue as Background Task Queue (ARQ)

    Client->>Client: 1. Calculate file SHA-256 hex digest & inspect MIME
    Client->>API: 2. POST /storage/upload-url (classification, file_name, mime, size, sha256)
    API->>Auth: 3. Verify AuthenticatedPrincipal & domain authorization
    Auth-->>API: Authorized
    API->>API: 4. Check classification policy (allowed MIME, max_size)
    alt Invalid MIME or Size
        API-->>Client: 422 Unprocessable Entity (StorageValidationError)
    end
    API->>Service: 5. presigned_put_url(PresignedUploadRequest)
    Service->>Service: 6. Generate object key: {namespace}/{entity_id}/{uuid}.{ext}
    Service->>R2: 7. Sign S3 PUT URL (bound to sha256 & content-type, TTL=900s)
    Service-->>API: Return PresignedUploadResponse (upload_url, headers, storage_ref)
    API->>DB: 8. INSERT INTO storage_objects (storage_ref, status='pending_upload', sha256...)
    API-->>Client: 9. HTTP 200 OK (upload_url, storage_ref, required_headers, expires_at)

    Note over Client,R2: Direct Binary Transfer (FastAPI Bypassed)
    Client->>R2: 10. HTTP PUT to upload_url<br/>Headers: Content-Type, x-amz-checksum-sha256<br/>Body: Raw Binary Stream
    alt Checksum Mismatch or Tampered Body
        R2-->>Client: 400 Bad Request (InvalidDigest / SignatureDoesNotMatch)
    else Successful Upload
        R2-->>Client: 200 OK (ETag returned)
    end

    Client->>API: 11. POST /storage/confirm-upload (storage_ref)
    API->>Service: 12. verify_object_exists(storage_ref)
    Service->>R2: S3 HeadObject(Bucket, Key)
    R2-->>Service: 200 OK (ContentLength, ETag)
    Service-->>API: Verified (True)
    API->>DB: 13. UPDATE storage_objects SET status='pending_scan', uploaded_at=NOW()
    API->>Queue: 14. Enqueue scan_object_job(storage_ref)
    API-->>Client: 15. HTTP 201 Created (status: 'pending_scan')
```

### 4. Components
1. **Upload Initiation Endpoint (`/storage/upload-url`)**: Validates client request against the classification policy matrix and generates signed upload parameters.
2. **Classification Policy Matrix**: Data-driven dictionary defining permitted MIME types, file size limits, and allowed extensions per storage classification.
3. **Upload Confirmation Endpoint (`/storage/confirm-upload`)**: Validates that Cloudflare R2 has indeed persisted the object before activating metadata.
4. **Stale Upload Sweeper**: Periodic maintenance worker marking `pending_upload` records older than 1 hour as `abandoned`.

### 5. Interfaces

#### Classification Policy Matrix Table
| Classification | Max File Size | Permitted MIME Types | Allowed File Extensions | Upload URL TTL |
|---|---|---|---|---|
| `public_resource` | 100 MB (104,857,600 B) | `application/pdf`, `image/jpeg`, `image/png`, `image/webp`, `audio/mpeg` | `.pdf`, `.jpg`, `.jpeg`, `.png`, `.webp`, `.mp3` | 15 minutes (900s) |
| `credential_document` | 20 MB (20,971,520 B) | `application/pdf`, `image/jpeg`, `image/png` | `.pdf`, `.jpg`, `.jpeg`, `.png` | 15 minutes (900s) |
| `clinical_intake` | 20 MB (20,971,520 B) | `application/pdf`, `image/jpeg`, `image/png` | `.pdf`, `.jpg`, `.jpeg`, `.png` | 10 minutes (600s) |
| `safeguarding_evidence` | 50 MB (52,428,800 B) | `application/pdf`, `image/jpeg`, `image/png`, `audio/mp4`, `audio/mpeg` | `.pdf`, `.jpg`, `.jpeg`, `.png`, `.m4a`, `.mp3` | 10 minutes (600s) |
| `session_recording` | 500 MB (524,288,000 B) | `video/mp4`, `video/webm` | `.mp4`, `.webm` | 30 minutes (1800s) |

#### Implementation of Presigned PUT Generator
```python
"""Presigned upload generation with cryptographic checksum binding."""
import base64
from datetime import datetime, timedelta, timezone


async def generate_presigned_put(
    client,
    bucket: str,
    key: str,
    content_type: str,
    sha256_hex: str,
    ttl_seconds: int = 900,
) -> Tuple[str, Dict[str, str]]:
    """
    Generate an S3 presigned PUT URL requiring exact Content-Type and SHA-256 checksum.
    Converts hex-encoded SHA-256 to base64 for x-amz-checksum-sha256 S3 requirement.
    """
    sha256_bytes = bytes.fromhex(sha256_hex)
    sha256_b64 = base64.b64encode(sha256_bytes).decode("ascii")

    params = {
        "Bucket": bucket,
        "Key": key,
        "ContentType": content_type,
        "ChecksumSHA256": sha256_b64,
    }

    url = await client.generate_presigned_url(
        ClientMethod="put_object",
        Params=params,
        ExpiresIn=ttl_seconds,
        HttpMethod="PUT",
    )

    required_headers = {
        "Content-Type": content_type,
        "x-amz-checksum-sha256": sha256_b64,
    }

    return url, required_headers
```

### 6. Dependencies
- Internal: `app.core.contracts.storage`, `psychhub_db.models.storage_objects`.
- External: `fastapi`, `aioboto3`, `hashlib`.

### 7. Security
- **Cryptographic Upload Binding**: S3 presigned URLs strictly bind `Content-Type` and `x-amz-checksum-sha256`. Clients cannot upload an executable file under a signed PDF URL, nor can they alter the file contents in transit.
- **Strict Size Limits**: The `file_size_bytes` parameter is verified against the classification policy before signing.
- **Short-Lived Expiration**: Upload URLs expire within 10 to 30 minutes, preventing replay attacks or unauthorized delayed use.
- **Zero Local Disk Buffering**: No uploaded data touches the backend container filesystem, eliminating disk space exhaustion attacks (CWE-400).

### 8. Failure Handling
- **Client Upload Failure / Network Drop**: Client receives network error from Cloudflare R2; client retries by re-requesting an upload URL or resuming if supported.
- **Tampered Checksum**: Cloudflare R2 returns HTTP 400 `InvalidDigest`; confirmation never occurs; record remains `pending_upload` and is eventually purged.
- **Unconfirmed Abandoned Uploads**: The stale upload cleaner sweeps `pending_upload` records older than 1 hour and issues S3 `delete_object` to clean any orphaned objects.

### 9. Testing
- `test_upload_url_rejects_disallowed_mime`: Request upload of `.exe` MIME `application/x-msdownload` under `credential_document` -> assert `422 Unprocessable Entity`.
- `test_upload_url_rejects_exceeded_size`: Request upload of 60 MB file under `safeguarding_evidence` (limit 50 MB) -> assert `422 Unprocessable Entity`.
- `test_confirm_upload_verifies_s3_existence`: Call `/confirm-upload` for a non-existent key -> mock S3 `head_object` raises `404` -> assert HTTP `404 Not Found`.

### 10. Acceptance Criteria
- [x] Direct client-to-R2 upload workflow implemented bypassing FastAPI process memory.
- [x] S3 presigned PUT URL binds `Content-Type` and `x-amz-checksum-sha256`.
- [x] Upload confirmation verifies binary presence via `head_object` before transitioning state.
- [x] Stale uploads automatically marked abandoned and reconciled.

---

## Submodule 5.3: Tiered Presigned Download Authorization & Access Control

### 1. Objective
Specify the tiered presigned download authorization workflow, providing time-bounded, short-lived signed GET URLs scaled to the sensitivity of the resource classification, while enforcing strict role-based access control, mandatory justification logging, and affirmative recording consent verification.

### 2. Scope
- Download negotiation endpoint: `POST /api/v1/storage/download-url`.
- Tiered lifespan policy matrix (5 minutes for safeguarding, 10 minutes for clinical intake, 15 minutes for credentials and recordings, 24 hours for public learning materials).
- Safeguarding evidence access control and mandatory audit logging to `sensitive_access_events`.
- Session recording playback authorization and participant consent validation.
- Public learning resources caching and Cloudflare CDN integration.

### 3. Architecture
Direct-to-client streaming via signed GET URLs protects confidential records while maintaining zero egress costs and high performance. When a user requests a file:
1. The backend authenticates the principal and evaluates domain-level authorization (e.g. checking whether the requester is the assigned safeguarding officer or an active session participant).
2. For high-audit domains (`safeguarding_evidence`, `clinical_intake`), the backend mandates a non-empty `purpose_reason` string and writes an immutable record to `sensitive_access_events` inside the same database transaction.
3. The storage service signs an S3 GET URL with a lifespan strictly determined by the classification tier.
4. The client receives the signed URL and streams the binary directly from Cloudflare R2 Edge.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Authorized User / Client App
    participant API as FastAPI Backend (/storage/download-url)
    participant Auth as Authorization & Safeguarding Guard
    participant Audit as Audit Service (psychhub_db)
    participant Storage as IStorageService (R2 Adapter)
    participant R2 as Cloudflare R2 Private Bucket

    Client->>API: 1. POST /storage/download-url (storage_ref, purpose_reason)
    API->>Auth: 2. Validate AuthenticatedPrincipal & Permissions

    alt Classification == safeguarding_evidence
        Auth->>Auth: Verify role in ['safeguarding_lead', 'safeguarding_officer']
        Auth->>Auth: Verify explicit case assignment (RLS / Assignment Table)
        alt Not Assigned or Missing Justification
            Auth-->>API: Reject (403 Forbidden / 422 Missing Reason)
            API-->>Client: 403 Forbidden ("Access denied to safeguarding evidence.")
        end
        API->>Audit: 3. INSERT INTO sensitive_access_events (actor, target, reason, IP)
        API->>Storage: 4. presigned_get_url(storage_ref, ttl=300s)
    else Classification == session_recording
        Auth->>Auth: Verify user was participant in session_id
        Auth->>Auth: Verify affirmative RecordingConsent exists
        API->>Audit: 3. INSERT INTO sensitive_access_events (actor, target, reason='Session playback')
        API->>Storage: 4. presigned_get_url(storage_ref, ttl=900s)
    else Classification == credential_document
        Auth->>Auth: Verify ownership (professional_id) or verifier role
        API->>Storage: 4. presigned_get_url(storage_ref, ttl=900s)
    else Classification == public_resource
        API->>Storage: 4. presigned_get_url(storage_ref, ttl=86400s)
    end

    Storage->>R2: 5. Generate Presigned GET URL with custom ResponseContentDisposition
    Storage-->>API: Return PresignedDownloadResponse (download_url, expires_at)
    API-->>Client: 6. HTTP 200 OK (download_url, expires_at, content_type)

    Note over Client,R2: Direct Binary Stream (FastAPI Bypassed)
    Client->>R2: 7. HTTP GET to download_url
    alt URL Expired (> TTL)
        R2-->>Client: 403 Forbidden (Request has expired)
    else Signature Valid & Within TTL
        R2-->>Client: 200 OK (Binary Stream with Content-Disposition)
    end
```

### 4. Components
1. **Download Dispatcher Endpoint (`/storage/download-url`)**: Central routing endpoint resolving storage reference, evaluating classification rules, and emitting download responses.
2. **Safeguarding Access Guard**: Specialized dependency verifying that the requesting principal is actively assigned to the safeguarding case linked to the requested evidence.
3. **Session Recording Consent Guard**: Specialized dependency verifying that both the therapist and client provided affirmative consent (`recording_consents` table) prior to recording creation.
4. **Audit Logging Interceptor**: Emits `SensitiveAccessEventEnvelope` records for high-sensitivity classifications.

### 5. Interfaces

#### Tiered Download Lifespan Policy Table
| Classification | Download URL Lifespan (TTL) | Authorization Policy | Audit Logging Requirement | Content-Disposition Header |
|---|---|---|---|---|
| `safeguarding_evidence` | **5 minutes (300 seconds)** | Strictly restricted to assigned Lead Safeguarding Officer or Case Investigator | Mandatory `SensitiveAccessEvent` with explicit `purpose_reason` | `attachment; filename="evidence_<id>.<ext>"` |
| `clinical_intake` | **10 minutes (600 seconds)** | Assigned Professional or owning Client | Mandatory `SensitiveAccessEvent` | `attachment; filename="intake_<id>.<ext>"` |
| `credential_document` | **15 minutes (900 seconds)** | Owning Professional or Staff with `credentials:verify` permission | Standard `AuditEvent` | `inline; filename="credential_<id>.<ext>"` |
| `session_recording` | **15 minutes (900 seconds)** | Verified Session Participants with affirmative `recording_consent` | Mandatory `SensitiveAccessEvent` | `attachment; filename="recording_<session>.<ext>"` |
| `public_resource` | **24 hours (86,400 seconds)** | Any authenticated user or public catalogue visitor | None (Edge CDN Cached) | `inline` or `attachment` |

#### Presigned GET URL Implementation with Response Headers
```python
"""Presigned GET generation with tiered TTL and content disposition overrides."""
from typing import Optional


async def generate_presigned_get(
    client,
    bucket: str,
    key: str,
    ttl_seconds: int,
    download_filename: Optional[str] = None,
    content_type: Optional[str] = None,
) -> Tuple[str, datetime]:
    """
    Generate an S3 presigned GET URL with strict TTL.
    Applies ResponseContentDisposition to enforce safe filename upon browser download.
    """
    params = {"Bucket": bucket, "Key": key}

    if download_filename:
        # Sanitize filename to prevent header injection
        safe_filename = download_filename.replace('"', "").replace(";", "")
        params["ResponseContentDisposition"] = f'attachment; filename="{safe_filename}"'

    if content_type:
        params["ResponseContentType"] = content_type

    url = await client.generate_presigned_url(
        ClientMethod="get_object",
        Params=params,
        ExpiresIn=ttl_seconds,
        HttpMethod="GET",
    )

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    return url, expires_at
```

### 6. Dependencies
- Internal: `app.core.contracts.auth`, `app.core.contracts.audit`, `psychhub_db.models.administration`, `psychhub_db.models.bookings`.
- External: `fastapi`, `aioboto3`.

### 7. Security
- **Strict Safeguarding Isolation**: Safeguarding evidence can NEVER be accessed via standard support or administrative tokens. Access strictly requires membership in `safeguarding_lead` or `safeguarding_officer` AND explicit case assignment.
- **Mandatory Justification Audit**: The API strictly rejects download requests for safeguarding or clinical evidence if `purpose_reason` is empty or shorter than 10 characters.
- **Aggressive 5-Minute Lifespan**: Safeguarding URLs expire in 300 seconds, neutralizing the threat of leaked or forwarded presigned links.
- **Anti-Sniffing & Attachment Enactment**: Sensitive documents enforce `ResponseContentDisposition: attachment`, preventing malicious SVG or HTML files from executing scripts in the user's browser context.

### 8. Failure Handling
- **Unauthorized Requester**: HTTP 403 Forbidden with canonical `ErrorResponse` envelope.
- **Missing Justification Reason**: HTTP 422 Unprocessable Entity with detail `"Justification reason is mandatory for sensitive clinical/safeguarding documents."`.
- **Expired S3 Link**: If a user attempts to use a link after TTL expires, Cloudflare R2 returns XML error `Request has expired` with HTTP 403. Client app prompts user to refresh link.

### 9. Testing
- `test_safeguarding_download_requires_reason`: Request download for safeguarding evidence without `purpose_reason` -> assert HTTP 422.
- `test_safeguarding_download_ttl_is_300s`: Request download for safeguarding evidence -> assert `expires_at` is between 295s and 300s from now.
- `test_unassigned_admin_cannot_download_safeguarding`: General admin attempts download of unassigned safeguarding evidence -> assert HTTP 403.
- `test_recording_download_requires_affirmative_consent`: Attempt recording download where client consent was not captured -> assert HTTP 403.

### 10. Acceptance Criteria
- [x] Tiered download lifespans strictly enforced per classification matrix (5m, 10m, 15m, 24h).
- [x] Mandatory audit logging to `sensitive_access_events` on every clinical and safeguarding download.
- [x] Response headers enforce `ResponseContentDisposition` preventing in-browser XSS execution.
- [x] Unassigned staff strictly prohibited from generating safeguarding download links.

---

## Submodule 5.4: Asynchronous Virus Scanning Hook & Object Lifecycle State Machine

### 1. Objective
Define the asynchronous virus scanning pipeline and comprehensive object lifecycle state machine, ensuring all uploaded binaries are analyzed for malware, trojans, and file format anomalies before being marked `available`, and isolating infected artifacts into an air-gapped quarantine bucket.

### 2. Scope
- Object state machine: `pending_upload`, `pending_scan`, `scanning`, `available`, `quarantined`, `deletion_pending`, `deleted`.
- Asynchronous scan worker integration via ARQ Redis background jobs.
- Antivirus scanning engine integration (ClamAV daemon / ClamD protocol).
- File signature (magic bytes) validation and MIME spoofing detection.
- Quarantine orchestration: cross-bucket copy, source purge, metadata lock, and security alert dispatch.

### 3. Architecture
Because Cloudflare R2 is an object store without built-in inline antivirus scanning, PsychHub implements an asynchronous scanning hook. When an upload is confirmed, the file enters `pending_scan`. In this state, download URLs cannot be generated by standard users.

An asynchronous ARQ worker processes the scan job:
1. Streams the binary from Cloudflare R2 through the ClamAV daemon (`INSTREAM` socket protocol).
2. Inspects magic bytes (file signature) against the declared MIME type.
3. If clean: Updates status in `storage_objects` to `available`. The file is now fully operational.
4. If infected or spoofed: Invokes `copy_object()` to move the object to the isolated `psychhub-quarantine-isolated` bucket, executes `delete_object()` to remove it from the production bucket, updates status to `quarantined`, and emits a critical security incident event.

```mermaid
stateDiagram-v2
    [*] --> PENDING_UPLOAD: presigned_put_url() generated
    
    PENDING_UPLOAD --> PENDING_SCAN: Client confirm_upload() (S3 HeadObject verified)
    PENDING_UPLOAD --> ABANDONED: Stale upload TTL expired (> 1 hour)
    ABANDONED --> [*]: Reconciled / purged

    PENDING_SCAN --> SCANNING: ARQ worker picks up scan_object_job
    
    SCANNING --> AVAILABLE: ClamAV Clean & Magic Bytes Match
    SCANNING --> QUARANTINED: Malware Detected OR MIME Spoofed
    
    AVAILABLE --> DELETION_PENDING: Domain entity soft-deleted
    DELETION_PENDING --> DELETED: Purge worker deletes from R2 & marks DB
    DELETION_PENDING --> AVAILABLE: Rollback / Undelete within grace period
    
    QUARANTINED --> QUARANTINE_LOCKED: Security Audit & Incident Report Filed
    QUARANTINE_LOCKED --> DELETED: Compliance Officer authorized purge

    DELETED --> [*]
```

### 4. Components
1. **`scan_object_job`**: Async background worker task executing ClamD stream analysis.
2. **`MagicByteValidator`**: Binary header inspector ensuring `.pdf` starts with `%PDF-`, `.png` with `\x89PNG`, `.jpg` with `\xFF\xD8\xFF`, etc.
3. **Quarantine Storage Controller**: Isolates infected objects into `psychhub-quarantine-isolated` with restricted encryption keys and zero external read access.
4. **Security Incident Dispatcher**: Emits domain events (`security.malware.detected`) alerting compliance and operations teams.

### 5. Interfaces

#### State Transition Matrix
| Source State | Event / Trigger | Target State | Permitted Actions | Transition Handler / Worker |
|---|---|---|---|---|
| `INITIAL` | `presigned_put_url()` | `pending_upload` | Client HTTP PUT to R2 | Storage API Endpoint |
| `pending_upload` | `confirm_upload()` | `pending_scan` | HeadObject verification | Storage API Endpoint |
| `pending_upload` | Expiration (> 1 hr) | `abandoned` | S3 Delete if present | Stale Upload Sweeper |
| `pending_scan` | Worker dequeue | `scanning` | ClamAV stream scan | ARQ Background Worker |
| `scanning` | Scan Passed | `available` | Full download access | Scan Worker |
| `scanning` | Malware / MIME Fraud | `quarantined` | Relocate to quarantine | Scan Worker |
| `available` | Entity delete | `deletion_pending` | Block new downloads | Domain Service / Outbox |
| `deletion_pending`| Purge job run | `deleted` | Permanent R2 deletion | Cleanup Worker |

#### Magic Bytes Header Mapping Table
| Permitted MIME Type | Required Magic Byte Hex Signature | Offset |
|---|---|---|
| `application/pdf` | `25 50 44 46` (`%PDF`) | 0 |
| `image/jpeg` | `FF D8 FF` | 0 |
| `image/png` | `89 50 4E 47 0D 0A 1A 0A` | 0 |
| `image/webp` | `52 49 46 46` (`RIFF`) ... `57 45 42 50` (`WEBP`) | 0, 8 |
| `audio/mpeg` | `49 44 33` (`ID3`) or `FF FB` / `FF F3` | 0 |
| `video/mp4` | `66 74 79 70` (`ftyp`) | 4 |

#### Asynchronous Scan Worker Implementation Snippet
```python
"""Asynchronous virus scanner worker task."""
import pyclamd
from app.core.contracts.storage import IStorageService


async def scan_object_worker(
    ctx: dict,
    storage_ref: str,
    declared_mime: str,
):
    storage: IStorageService = ctx["storage_service"]
    clamd_client = pyclamd.ClamdAsyncNetworkSocket(host="clamav-service", port=3310)

    # 1. Inspect initial chunks for Magic Bytes
    chunk_generator = storage.get_stream(storage_ref)
    header_bytes = b""
    async for chunk in chunk_generator:
        header_bytes += chunk
        if len(header_bytes) >= 32:
            break

    if not validate_magic_bytes(header_bytes, declared_mime):
        await quarantine_object(
            storage, storage_ref, reason=f"MIME spoofing detected for {declared_mime}"
        )
        return {"status": "quarantined", "reason": "mime_spoofing"}

    # 2. Stream entire object to ClamAV socket
    scan_stream = storage.get_stream(storage_ref)
    scan_result = await clamd_client.instream_async(scan_stream)

    if scan_result is not None:
        virus_name = scan_result.get("stream", ["UNKNOWN"])[1]
        await quarantine_object(
            storage, storage_ref, reason=f"Malware detected: {virus_name}"
        )
        return {"status": "quarantined", "virus": virus_name}

    # 3. Mark clean
    await update_storage_object_status(storage_ref, status="available")
    return {"status": "available"}
```

### 6. Dependencies
- Internal: `app.core.contracts.storage`, `psychhub_db.models.storage_objects`.
- External: `arq>=0.25.0`, `pyclamd>=0.5.0` (or ClamAV network daemon protocol).

### 7. Security
- **Quarantine Isolation**: The quarantine bucket (`psychhub-quarantine-isolated`) resides under a separate IAM policy denying all public and standard internal API access.
- **Fail-Secure Download Blocker**: `presigned_get_url` strictly checks `status == 'available'`. If an object is `pending_scan` or `quarantined`, download URL generation fails with `StorageObjectNotAvailableError`.
- **MIME Sniffing Prevention**: Attackers attempting to bypass security by renaming `.exe` to `.pdf` are stopped immediately by magic byte header verification.

### 8. Failure Handling
- **ClamAV Service Unavailability**: If the scanner daemon is unreachable, the task retries with exponential backoff (up to 5 attempts). Objects remain in `pending_scan` state (fail-secure).
- **Scanner Timeout on Large Files**: Videos (> 100 MB) are processed in streaming 4 MB chunks with a 600-second task timeout.

### 9. Testing
- `test_clean_pdf_transitions_to_available`: Mock ClamAV clean response -> assert status updates to `available`.
- `test_infected_file_moved_to_quarantine`: Feed EICAR test string signature -> assert object moved to quarantine bucket and status set to `quarantined`.
- `test_mime_spoofing_rejected`: Send file with extension `.pdf` containing raw PE executable header `MZ` (`4D 5A`) -> assert quarantine triggered for MIME spoofing.

### 10. Acceptance Criteria
- [x] Object lifecycle state machine enforces discrete states from `pending_upload` to `available` / `quarantined`.
- [x] Download requests blocked for any file not in `available` state.
- [x] ClamAV streaming scan and magic byte signature verification executed asynchronously.
- [x] Infected files quarantined automatically and security events logged.

---

## Submodule 5.5: Relational Metadata Persistence & Zero-Binary PostgreSQL Constraint

### 1. Objective
Establish the relational metadata architecture in PostgreSQL (`psychhub_db`), enforcing the strict zero-binary storage constraint while maintaining referential integrity, ownership tracking, data classification tags, and checksum audits across all domain models.

### 2. Scope
- Zero-binary schema mandate and data type prohibitions.
- Relational schema mapping across domain models:
  - `credential_documents` (Professional licenses & certifications).
  - `safeguarding_evidence` (Critical child & vulnerable adult evidence).
  - `recordings` & `recording_consents` (Jitsi/Jibri psychotherapy sessions).
  - `resources` & `resource_attachments` (Programme lesson materials).
  - `storage_objects` (Unified operational lifecycle registry).
- Unique constraints, foreign keys, and cascading delete policies.

### 3. Architecture
The database layer maintains absolute separation between metadata and binary content. Relational tables store only scalar attributes: string URIs (`storage_ref`), hex-encoded hashes (`sha256_checksum`), MIME types, file sizes, and ownership links.

To provide centralized operational management (virus scan status, soft deletes, lifecycle transitions) while preserving domain-specific foreign keys, the architecture employs a unified `storage_objects` registry linked to domain tables via the unique `storage_ref` key.

```mermaid
erDiagram
    USERS ||--o{ CREDENTIAL_DOCUMENTS : "owns"
    USERS ||--o{ SAFEGUARDING_EVIDENCE : "uploaded_by"
    USERS ||--o{ RECORDING_CONSENTS : "grants"
    
    PROFESSIONAL_CREDENTIALS ||--o{ CREDENTIAL_DOCUMENTS : "contains"
    SAFEGUARDING_CASES ||--o{ SAFEGUARDING_EVIDENCE : "attaches"
    SESSIONS ||--o{ RECORDINGS : "recorded_in"
    RECORDING_CONSENTS ||--o{ RECORDINGS : "authorizes"
    
    PROGRAMMES ||--o{ RESOURCE_ATTACHMENTS : "references"
    RESOURCES ||--o{ RESOURCE_ATTACHMENTS : "attached_to"
    
    STORAGE_OBJECTS ||--|| CREDENTIAL_DOCUMENTS : "tracks metadata"
    STORAGE_OBJECTS ||--|| SAFEGUARDING_EVIDENCE : "tracks metadata"
    STORAGE_OBJECTS ||--|| RECORDINGS : "tracks metadata"
    STORAGE_OBJECTS ||--|| RESOURCES : "tracks metadata"

    STORAGE_OBJECTS {
        uuid id PK
        varchar storage_ref UK "r2://bucket/namespace/key"
        varchar classification "credential | safeguarding | recording | public"
        varchar status "pending_upload | pending_scan | available | quarantined | deletion_pending"
        varchar sha256_checksum "Hex 64-char SHA-256"
        varchar mime_type "e.g. application/pdf"
        integer file_size_bytes
        varchar bucket_name
        varchar object_key
        uuid owner_user_id FK
        timestamptz uploaded_at
        timestamptz created_at
        timestamptz updated_at
    }

    CREDENTIAL_DOCUMENTS {
        uuid id PK
        uuid credential_id FK "professional_credentials.id"
        varchar storage_ref UK
        varchar file_name
        integer file_size_bytes
        varchar mime_type
        varchar sha256_checksum
        timestamptz uploaded_at
    }

    SAFEGUARDING_EVIDENCE {
        uuid id PK
        uuid case_id FK "safeguarding_cases.id"
        varchar storage_ref UK
        text description
        varchar mime_type
        integer file_size_bytes
        varchar sha256_checksum
        uuid uploaded_by_user_id FK "users.id"
        timestamptz uploaded_at
    }

    RECORDINGS {
        uuid id PK
        uuid session_id FK "sessions.id"
        uuid recording_consent_id FK "recording_consents.id"
        varchar storage_ref UK
        integer file_size_bytes
        integer duration_seconds
        varchar mime_type
        varchar sha256_checksum
        varchar recording_status
        timestamptz created_at
    }

    RESOURCES {
        uuid id PK
        varchar title
        text description
        varchar resource_type
        varchar storage_ref UK
        integer file_size_bytes
        varchar mime_type
        timestamptz created_at
    }
```

### 4. Components
1. **`storage_objects` Operational Registry**: Master table tracking storage lifecycle state, scanning flags, and Cloudflare R2 bucket/key mappings.
2. **Domain Storage Tables**: Strongly typed Phase 5 tables in `psychhub_db` carrying domain context (e.g., `safeguarding_evidence.case_id`).
3. **Relational Constraints**: Database-level foreign keys, unique constraints on `storage_ref`, and check constraints prohibiting negative file sizes.
4. **Zero-Binary CI Linter**: Automated architectural test inspecting all SQLAlchemy models to guarantee zero `LargeBinary` or `BYTEA` column declarations.

### 5. Interfaces

#### Relational Schema Definition (`psychhub_db.models.storage`)
```python
"""Authoritative Storage Metadata Relational Models (psychhub_db)."""
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from psychhub_db.core.base import Base


class StorageObject(Base):
    """Authoritative operational registry for all storage artifacts."""

    __tablename__ = "storage_objects"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    storage_ref: Mapped[str] = mapped_column(
        String(512), unique=True, nullable=False, index=True
    )
    classification: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending_upload", nullable=False, index=True
    )
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    bucket_name: Mapped[str] = mapped_column(String(128), nullable=False)
    object_key: Mapped[str] = mapped_column(String(384), nullable=False)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    quarantine_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "file_size_bytes > 0", name="ck_storage_objects_size_positive"
        ),
        CheckConstraint(
            "status IN ('pending_upload', 'pending_scan', 'scanning', 'available', 'quarantined', 'deletion_pending', 'deleted', 'abandoned')",
            name="ck_storage_objects_status_enum",
        ),
        Index("ix_storage_objects_pending_scan", "status", "created_at"),
    )
```

### 6. Dependencies
- Internal: `psychhub_db.core.base`, `psychhub_db.models.identity.User`.
- External: `sqlalchemy>=2.0.30`, `psycopg>=3.2.0`.

### 7. Security
- **Prohibition of Binary Blobs (`BYTEA`)**: PostgreSQL storage of binaries causes WAL log amplification, memory fragmentation, and database connection timeouts during large queries. The schema enforces that only string references are stored.
- **Foreign Key Integrity**: Deleting a user does NOT automatically cascade to delete safeguarding evidence or session recordings; soft-deletion and legal hold rules prevent accidental data loss.
- **Checksum Tamper Evidence**: The database stores the original client-computed `sha256_checksum`. Periodic audits can re-read the R2 object stream and verify the hash against PostgreSQL to detect silent corruption or unauthorized S3 mutations.

### 8. Failure Handling
- **Duplicate `storage_ref` Collision**: S3 keys incorporate UUIDv4 values (`uuid.uuid4()`), guaranteeing global uniqueness ($P(\text{collision}) \approx 0$).
- **Orphan Database Records**: If an upload is never confirmed, the record remains in `pending_upload` and is reclaimed by the stale upload sweeper after 60 minutes.

### 9. Testing
- `test_zero_binary_models`: Automated test traversing all SQLAlchemy models in `psychhub_db` and asserting that zero columns use `LargeBinary` or `BYTEA`.
- `test_storage_ref_uniqueness`: Attempt inserting two `storage_objects` with identical `storage_ref` -> assert unique constraint violation.
- `test_file_size_positive_check`: Attempt inserting `file_size_bytes = 0` or negative -> assert `CheckConstraint` violation.

### 10. Acceptance Criteria
- [x] Zero binary blobs stored in PostgreSQL; relational tables store scalar metadata only.
- [x] Canonical `storage_ref` linked across domain tables (`credential_documents`, `safeguarding_evidence`, `recordings`, `resources`).
- [x] `storage_objects` operational registry tracks scanning, lifecycle status, and checksums.
- [x] Positive file size check constraints and status enumerations enforced at the database layer.

---

## Submodule 5.6: Object Retention, Soft Deletion & Decoupled Cleanup Architecture

### 1. Objective
Specify the object retention, soft deletion, and decoupled cleanup architecture, reconciling Kenya statutory retention requirements (KMPDC 7-year medical records, Tax Act 5-year invoices, Children Act 2022 safeguarding holds) with GDPR/DPA Right to Erasure, while preventing distributed dual-deletion inconsistencies.

### 2. Scope
- Two-phase object deletion protocol (`deletion_pending` -> physical purge).
- Decoupled deletion queue via transactional outbox and ARQ background jobs.
- Statutory retention schedules and automated lifecycle expiration policies.
- Legal hold overrides blocking deletion of safeguarding, clinical, and financial artifacts.
- Orphan artifact reconciliation and bucket garbage collection.

### 3. Architecture
Deleting an object across both PostgreSQL and Cloudflare R2 introduces a distributed state hazard: if PostgreSQL commits a deletion and the network drops before S3 `delete_object` executes, the binary remains orphaned in R2 forever, leaking storage costs and violating data erasure promises. Conversely, if S3 deletes the binary first and the database transaction aborts, the database references a non-existent object.

To guarantee 100% consistency:
1. **Phase 1 (Soft Deletion & Outbox Event)**: The domain service marks the record as `deletion_pending` in `storage_objects` and inserts a `storage.object.purge` event into `outbox_events` within the same atomic database transaction. Download access is revoked instantly.
2. **Phase 2 (Decoupled Physical Purge)**: An asynchronous worker reads the outbox queue, calls `delete_object()` against Cloudflare R2, and upon successful S3 confirmation, updates the database status to `deleted`.
3. **Legal Hold Interlock**: Before any deletion request is queued, the engine queries `data_retention_holds`. If an active hold covers the entity, deletion is rejected with `LEGAL_HOLD_ACTIVE`.

```mermaid
sequenceDiagram
    autonumber
    actor User as Data Subject / Admin
    participant API as FastAPI Backend (/storage/delete)
    participant HoldGuard as Legal Hold Evaluator
    participant DB as PostgreSQL (psychhub_db)
    participant Outbox as outbox_events Table
    participant Queue as Background Worker (ARQ)
    participant R2 as Cloudflare R2 Storage

    User->>API: 1. Request Deletion (storage_ref)
    API->>HoldGuard: 2. Check active holds for linked entity (user_id / case_id)
    alt Active Legal Hold Exists
        HoldGuard-->>API: Hold Active (data_retention_holds)
        API-->>User: 409 Conflict (LEGAL_HOLD_ACTIVE: "Deletion prohibited by statutory hold.")
    else No Hold Active
        HoldGuard-->>API: Clear to delete
        API->>DB: 3. BEGIN TRANSACTION
        API->>DB: UPDATE storage_objects SET status='deletion_pending', updated_at=NOW()
        API->>Outbox: INSERT INTO outbox_events (event_type='storage.object.purge', payload)
        API->>DB: COMMIT TRANSACTION
        API-->>User: 202 Accepted (status: 'deletion_pending')

        Note over Outbox,Queue: Asynchronous Decoupled Purge
        Queue->>Outbox: 4. Poll pending purge jobs (FOR UPDATE SKIP LOCKED)
        Queue->>R2: 5. delete_object(Bucket, Key)
        alt R2 Transient Error (5xx / Timeout)
            R2-->>Queue: Error / Timeout
            Queue->>Queue: Retry with exponential backoff (max 5 attempts)
        else R2 Success
            R2-->>Queue: 204 No Content (Deleted)
            Queue->>DB: 6. UPDATE storage_objects SET status='deleted', purged_at=NOW()
            Queue->>Outbox: 7. Mark outbox event 'published'
        end
    end
```

### 4. Components
1. **Legal Hold Guard**: Pre-deletion interceptor evaluating active rows in `data_retention_holds`.
2. **Transactional Outbox Purge Relay**: Guarantees zero missed deletion commands across process crashes.
3. **Storage Purge Worker**: Idempotent background job executing S3 `delete_object` and recording confirmation.
4. **Bucket Reconciliation Auditor**: Weekly cron job comparing S3 object inventories against PostgreSQL `available` rows to detect orphaned files.

### 5. Interfaces

#### Statutory Retention Schedule Matrix
| Data Domain | Classification | Governing Authority | Mandatory Minimum Retention | Legal Hold Override Behavior |
|---|---|---|---|---|
| **Safeguarding Evidence** | `safeguarding_evidence` | Children Act 2022 / KMPDC | **Permanent or 10 years past age of majority** | Deletion strictly blocked by active safeguarding hold |
| **Session Recordings** | `session_recording` | KMPDC / Client Contract | **7 years** from session date (unless client requests earlier erasure without hold) | Overrides erasure if complaint or clinical incident open |
| **Clinical Intake Forms** | `clinical_intake` | KMPDC Ethics Rules | **7 years** from date of treatment conclusion | Overrides erasure if regulatory inquiry active |
| **Professional Credentials**| `credential_document` | KPA / KMPDC / KCPA | **5 years** post professional account termination | Required for audit of historical practice authorizations |
| **Programme Resources** | `public_resource` | Commercial / Copyright | Until programme retirement + 1 year | No legal hold applicable; soft-delete immediately |

#### Two-Phase Purge Service Implementation
```python
"""Two-phase storage deletion with legal hold verification."""
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from psychhub_db.models.storage_objects import StorageObject
from psychhub_db.models.audit import DataRetentionHold


async def initiate_object_deletion(
    db: Session,
    storage_ref: str,
    requested_by_user_id: UUID,
    reason: str,
) -> None:
    # 1. Lookup storage object
    obj = (
        db.query(StorageObject)
        .filter(StorageObject.storage_ref == storage_ref)
        .first()
    )
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Object not found."
        )

    # 2. Evaluate Legal Holds
    active_hold = (
        db.query(DataRetentionHold)
        .filter(
            DataRetentionHold.target_entity_id == obj.owner_user_id,
            DataRetentionHold.is_active == True,
        )
        .first()
    )

    if active_hold:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Deletion prohibited by active legal hold: '{active_hold.hold_reason}' (Hold ID: {active_hold.id}).",
        )

    # 3. Soft Delete and enqueue purge via Transactional Outbox
    obj.status = "deletion_pending"
    db.execute(
        """
        INSERT INTO outbox_events (event_type, payload, status)
        VALUES ('storage.object.purge', :payload, 'pending')
        """,
        {
            "payload": {
                "storage_ref": storage_ref,
                "bucket": obj.bucket_name,
                "key": obj.object_key,
                "requested_by": str(requested_by_user_id),
                "reason": reason,
            }
        },
    )
    db.commit()
```

### 6. Dependencies
- Internal: `app.core.contracts.storage`, `psychhub_db.models.audit.DataRetentionHold`, `psychhub_db.models.storage_objects`.
- External: `aioboto3`, `sqlalchemy`.

### 7. Security
- **Legal Hold Precedence**: The Kenya Data Protection Act 2019 (Section 40) explicitly provides that data subject erasure rights are subject to statutory retention obligations. The deletion workflow guarantees that active holds prevent unlawful data destruction.
- **Audit Logging of Deletions**: Every soft-delete and physical purge records an immutable row in `audit_events` capturing the requester, reason, and previous `sha256_checksum`.
- **Idempotent S3 Purge**: S3 `delete_object` returns success even if the key is already deleted, ensuring workers can safely retry failed network attempts without raising false errors.

### 8. Failure Handling
- **Transient S3 Outage**: Outbox events remain in `pending` or `failed` state and are retried with exponential backoff.
- **Rollback Safety**: Because database status is flipped to `deletion_pending` within the transaction, downloads are immediately blocked even before the S3 worker finishes physical deletion.

### 9. Testing
- `test_legal_hold_blocks_deletion`: Create active `DataRetentionHold` for user -> attempt deletion of linked `storage_ref` -> assert HTTP 409 `LEGAL_HOLD_ACTIVE`.
- `test_two_phase_purge_outbox_integration`: Call deletion without hold -> assert `storage_objects.status == 'deletion_pending'` and outbox row inserted.
- `test_worker_physical_purge`: Worker executes S3 `delete_object` -> assert S3 returns success and DB updates to `deleted`.

### 10. Acceptance Criteria
- [x] Two-phase deletion pattern implemented via transactional outbox, eliminating dual-write deletion split-brain.
- [x] Active legal holds strictly block and reject deletion requests with HTTP 409.
- [x] Statutory retention schedules documented for all 5 storage classifications.
- [x] Automated reconciliation audits prevent orphaned S3 binaries.

---

## Deliverable Summary & Verification Matrix

This architecture document fulfills all requirements for **Deliverable 5 (`SPEC-BE-WS01-DEL-05`)** of the PsychHub Phase 6 Wave 1 Group A Backend Foundation.

| Requirement Area | Specification Location | Architecture Artifact | Verification Command / Method |
|---|---|---|---|
| **System Component Topology** | Executive Summary | Mermaid Architecture Component Diagram | Visual Inspection & Parser Validation |
| **Provider-Independent Protocol** | Submodule 5.1 | `IStorageService` Python Protocol & Schemas | `test_storage_ref_parsing`, Protocol conformance |
| **Presigned Upload & Checksum Binding** | Submodule 5.2 | Mermaid Sequence Diagram & PUT Implementation | S3v4 signature and checksum verification test |
| **Tiered Presigned Download Authorization** | Submodule 5.3 | Mermaid Sequence Diagram & Policy Matrix | Safeguarding 5m TTL test & access guard unit tests |
| **Asynchronous Virus Scanning State Machine** | Submodule 5.4 | Mermaid State Transition Diagram & ClamAV Hook | State transition test & EICAR test string quarantine |
| **Zero-Binary PostgreSQL Constraint** | Submodule 5.5 | Mermaid Entity Relationship Diagram & Schema | CI lint test asserting zero `LargeBinary` / `BYTEA` |
| **Object Retention & Two-Phase Deletion** | Submodule 5.6 | Sequence Diagram & Outbox Integration | Legal hold override test & outbox worker test |
| **10-Section Submodule Compliance** | Submodules 5.1–5.6 | All 6 Submodules feature all 10 Standard Sections | Programmatic structural verification |

*Specification authored by Agent A04 (Storage Architecture & Cloudflare R2) in collaboration with Agent A00 (Group Lead / Foundation Architect). Approved for G1 Freeze.*
