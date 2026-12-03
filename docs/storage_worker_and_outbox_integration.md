# A06 Private Object Storage, Background Worker & Transactional Outbox Foundation

**Specialist Owner:** Agent A06  
**Reporting Lead:** Agent A00 (Foundation Group Lead)  
**Coordinated Interfaces:** A00 (`contracts.storage.provider.v1`, `contracts.jobs.background.v1`), A03 (`psychhub_db`), A05 (Audit & Security Redaction)

---

## 1. Private Cloudflare R2 Storage Abstraction (`app/core/storage/`)

The storage subsystem implements `IStorageService` (`contracts.storage.provider.v1`) with strict private-by-default invariants:

- **Zero Public Exposure**: Objects are stored in private Cloudflare R2 buckets using canonical references (`r2://<bucket>/<classification>/<uuid>.<ext>`).
- **Cryptographic Upload Constraints**: `generate_presigned_upload()` binds both `Content-Type` and `x-amz-checksum-sha256` into AWS Signature v4 (`s3v4`) PUT URLs using `region_name="auto"` and path-style addressing.
- **Strict MIME Validation**: Disallowed file types (such as executables) are rejected before URL generation via `ALLOWED_CONTENT_TYPES`.
- **Tiered Short-Lived Presigned Download URLs**:
  - `safeguarding_evidence`: **300 seconds (5 minutes)**
  - `clinical_intake`: **600 seconds (10 minutes)**
  - `credential_document`: **900 seconds (15 minutes)**
  - `session_recording`: **900 seconds (15 minutes)**
  - `public_resource`: **86,400 seconds (24 hours)**
- **Metadata Separation**: Object metadata (`ObjectMetadataDTO`: size, ETag, SHA-256 checksum, content-type) is retrieved via `HEAD` requests (`get_object_metadata`) and stored separately from raw binary streams (`get_stream`).
- **Hermetic Mock Parity**: `MockStorageService` provides full in-memory parity for unit tests without requiring external cloud credentials. Live R2 integration tests are gated behind `R2_LIVE_TEST=1`.

---

## 2. Background Worker Infrastructure (`app/core/worker/`)

The background task subsystem implements `BackgroundJobServiceProtocol` (`contracts.jobs.background.v1`) backed by ARQ and Redis:

- **Worker Bootstrap (`WorkerSettings`)**: Configures `on_startup`, `on_shutdown`, Redis connection pool settings, concurrency limits (`max_jobs=20`), and execution timeout (`job_timeout=300s`).
- **Task Registration (`@register_task`)**: Wraps async task functions with structured logging, sensitive payload redaction (via A05's `sanitize_audit_metadata`), exponential backoff retry scheduling (`arq.Retry`), and dead-letter logging when retries are exhausted.
- **Deterministic Idempotency**: `JobSubmission.job_id` deduplicates repeated submissions so retried HTTP requests or outbox replays do not trigger duplicate side effects.

---

## 3. Formal Schema Gap Report: Transactional Outbox (`outbox_events`)

Per Task 8 and Task 9 (*"Inspect the actual database schema for a transactional outbox before implementing consumers"* and *"If the required outbox does not physically exist, report the gap. Do not create schema without approval"*):

### 3.1 Schema Inspection Findings
1. We inspected all ORM models in `database/src/psychhub_db/models/` and all migration revisions in `database/alembic/versions/`.
2. **Finding**: The `outbox_events` table described in Wave 1 planning specifications (`docs/specifications/wave1_group_a/background_processing_recommendation.md`) **does NOT physically exist** in the authoritative Phase 5 database package (`psychhub_db`).
3. **Compliance Action**: In strict adherence to Batch 1 governance rules (*"No ordinary specialist directly modifies the authoritative schema"* and *"Do not invent an outbox table"*), no unapproved migration or ORM table was added to `psychhub_db`.

### 3.2 Outbox Interface & Safe Fallback (`app/core/events/outbox.py`)
- `check_outbox_table_exists(session)` dynamically inspects the physical database schema for `outbox_events`.
- `FallbackTransactionalOutboxService` implements `TransactionalOutboxProtocol`:
  - When `outbox_events` is absent in the database, it logs a structured architectural gap warning and buffers the `OutboxEventRecord` safely in memory without failing caller transactions or mutating the database schema.
  - Once the formal schema migration for `outbox_events` is approved by Agent 00 / Database Governance and applied via Alembic, `FallbackTransactionalOutboxService.record_event()` automatically transitions to executing transactional `INSERT INTO outbox_events` statements within the caller's session.
