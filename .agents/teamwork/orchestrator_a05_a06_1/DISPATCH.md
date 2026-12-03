## 2026-11-10T21:31:56Z
Implement shared security-context propagation, PostgreSQL RLS integration, and audit hooks (A05) alongside shared private object-storage and background-worker infrastructure (A06) for the PsychHub backend foundation.

Integrity mode: development

Governing document: `PsychHub_Batch_1_Master_Execution_and_Agent_Dispatch_Blueprint_v1.0.pdf` and architecture specifications in `docs/specifications/wave1_group_a/`.

## Requirements

### R1. Security Context, RLS Propagation, and Audit Hooks (A05)
Implement a request-scoped security context and propagate authenticated user and role context into database transactions using verified transaction-local context variables (SET LOCAL or verified equivalent). Ensure pooled database connections cannot retain another user's identity context across requests, with no user identity stored in global mutable state. Define shared audit hooks for sensitive operations. Coordinate interfaces with A00, A02, and A03, and document missing or unsupported database policies rather than inventing them.

### R2. Private Object Storage Abstraction (A06)
Implement or complete the shared Cloudflare R2 private object-storage abstraction supporting private object access, upload and download operations, short-lived presigned URLs where appropriate, and clear separation of storage metadata from object bytes. Do not expose private storage publicly, do not hardcode R2 credentials, and do not implement domain-specific upload, payment, email, or recording workflows.

### R3. Background Worker and Outbox Foundation (A06)
Implement worker bootstrap and task registration according to the documented stack, establishing retry, timeout, idempotency, and failure-handling conventions. Inspect the physical database schema for a transactional outbox before implementing consumers; if the outbox table does not physically exist, report the gap and do not create schema without approval. Coordinate interfaces with A00, A03, and A05.

### R4. Security and Isolation Invariants
Enforce default deny, least privilege, zero cross-request identity leakage, and ensure no sensitive credentials or personal data appear in logs.

## Verification Resources
- Test framework: `pytest`
- Architecture specifications: `docs/specifications/wave1_group_a/`
- Existing database package and test configurations: `database/`
- Local mock fixtures for database session isolation and Cloudflare R2 client

## Acceptance Criteria

### Security Context & RLS Isolation
- [ ] Authenticated user and role context safely propagates into database transactions via transaction-local variables (SET LOCAL or verified equivalent).
- [ ] Pooled database connections cannot retain another user's identity context after transaction completion or connection reuse.
- [ ] Missing authentication context results in access denial (default deny).
- [ ] Shared audit hooks trigger on sensitive operations without logging sensitive credentials or personal data.
- [ ] PostgreSQL integration tests pass, verifying transaction isolation, connection pool reuse, identity reset, missing context denial, and audit behavior.

### Object Storage & Worker Infrastructure
- [ ] Cloudflare R2 private storage abstraction enforces private object access and supports short-lived presigned URLs.
- [ ] Storage metadata remains strictly separated from object bytes.
- [ ] Worker bootstrap registers tasks with defined retry, timeout, idempotency, and error-handling conventions.
- [ ] Automated tests pass and clearly distinguish mocked R2 tests from real R2 tests.
- [ ] Transactional outbox interface validates against the physical database schema, reporting gaps without creating unapproved tables.

Working directory: .agents/teamwork/orchestrator_a05_a06_1/
Identity: teamwork_orchestrator
Original request file: .agents/teamwork/ORIGINAL_REQUEST.md
