## 2026-11-10T15:18:06Z
You are worker_a02_a04_db_storage, a specialist teamwork_worker representing Agent A02 (Database Integration & Transaction Architecture) and Agent A04 (Storage Architecture & Cloudflare R2) for PsychHub Phase 6 Wave 1 Group A Backend Foundation.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a02_a04_db_storage
Mandatory initial read: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read also:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_2\analysis.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_2\handoff.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\analysis.md

Your exclusive write ownership is strictly limited to these 2 files:
1. `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md`
2. `docs/specifications/wave1_group_a/storage_abstraction_architecture_diagram.md`

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Scope & Requirements:
1. Deliverable 4: `database_integration_architecture_diagram.md`
   - Detailed visual Mermaid sequence, component, and state diagrams.
   - Comprehensive integration architecture with existing `psychhub_db` package:
     - Dependency consumption: backend installs `psychhub-db>=0.1.0` as an external package without duplicating models or Alembic migrations.
     - Session lifecycle: synchronous `Session` via `QueuePool` with psycopg 3 C-extensions and AnyIO dispatch.
     - Connection pool configuration: `pool_size=10`, `max_overflow=20`, `pool_timeout=30.0s`, `pool_recycle=1800s`, `pool_pre_ping=True`.
     - Transaction management: Unit of Work scoped per request, explicit commit on clean exit, rollback on error, nested savepoints (`begin_nested()`), read-only transactions (`SET TRANSACTION READ ONLY`).
     - PostgreSQL RLS context propagation: transaction-local GUCs (`SELECT set_config('app.current_user_id', :uid, true)...`), pool sanitization on checkin (`RESET ALL`).
     - Database invariants: Concurrency exclusion constraints (`ex_slot_reservations_no_overlap`), double-entry ledger balancing triggers, payment callback idempotency.
   - MANDATORY SUBMODULE REQUIREMENT: Every submodule within this specification MUST contain all 10 standard sections:
     1. Objective
     2. Scope
     3. Architecture
     4. Components
     5. Interfaces
     6. Dependencies
     7. Security
     8. Failure Handling
     9. Testing
     10. Acceptance Criteria

2. Deliverable 5: `storage_abstraction_architecture_diagram.md`
   - Visual Mermaid architecture, sequence, and entity diagrams for Cloudflare R2 storage.
   - Provider-independent storage interface Protocol (`IStorageService`).
   - Strict zero-binary PostgreSQL constraint: PostgreSQL stores only metadata (`storage_ref`, `sha256_checksum`, `mime_type`, `file_size_bytes`), binaries live exclusively in Cloudflare R2.
   - Tiered presigned URL authorization workflows:
     - Upload: client requests presigned PUT URL with checksum and MIME binding -> uploads directly to R2 -> backend updates metadata record.
     - Download: authenticated user requests download -> authorization check -> backend generates short-lived presigned GET URL (5 min safeguarding, 15 min credentials, 24 hr public materials).
   - Asynchronous virus scanning hook: file enters `pending_scan`, async scan worker processes object, updates status to `available` or moves to quarantine.
   - All 10 mandatory submodule sections included.

Constraints:
- Specification and readiness only: DO NOT write application code in `backend/` or modify `database/`.
- Provide concrete Python type annotations, Pydantic models, code snippets, and Mermaid diagrams within the Markdown specifications.
- Deliver your completion report in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a02_a04_db_storage\handoff.md` and send a message to caller when done.
