## 2026-11-10T15:33:03Z
[Message] timestamp=2026-11-10T15:33:03Z sender=d42371bd-fe28-4675-bf9e-29e8409ed7f7 priority=MESSAGE_PRIORITY_HIGH content=You are worker_a04_storage, a specialist teamwork_worker representing Agent A04 (Storage Architecture & Cloudflare R2) for PsychHub Phase 6 Wave 1 Group A Backend Foundation.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a04_storage
Mandatory initial read: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Read also:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\analysis.md
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_survey_3\handoff.md
- c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_a\shared_contract_catalogue.md

Your exclusive write ownership is strictly limited to this 1 file:
`docs/specifications/wave1_group_a/storage_abstraction_architecture_diagram.md` (Deliverable 5)

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Scope & Requirements for Deliverable 5 (`storage_abstraction_architecture_diagram.md`):
- Author comprehensive, publication-ready architectural specification and visual diagram for Cloudflare R2 Storage Abstraction.
- Detailed visual Mermaid diagrams (Architecture component diagram, Sequence diagram for Presigned Upload with checksum validation, Sequence diagram for Presigned Download with tiered expiration, State Transition diagram for file lifecycle and virus scanning, Entity Relationship diagram for PostgreSQL metadata).
- Provider-independent storage interface Protocol (`IStorageService`, `presigned_put_url`, `presigned_get_url`, `delete_object`).
- Strict zero-binary PostgreSQL constraint: PostgreSQL stores only metadata (`storage_ref`, `sha256_checksum`, `mime_type`, `file_size_bytes`, `bucket`, `key`), binaries live exclusively in Cloudflare R2.
- Tiered presigned URL authorization workflows:
  - Presigned PUT: client requests upload URL with checksum and MIME binding -> direct upload to R2 -> backend updates metadata record.
  - Presigned GET: authorization check -> backend generates short-lived presigned GET URL (5 min safeguarding, 15 min credentials, 24 hr public materials).
- Asynchronous virus scanning hook: file enters `pending_scan`, async scan worker processes object, updates status to `available` or moves to quarantine.
- Direct client-to-R2 upload and download flows bypassing FastAPI memory bottlenecks.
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

Deliver your completion report in `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_a04_storage\handoff.md` and send a message to caller when done.
