# Scope: A05 & A06 Shared Backend Infrastructure

## Architecture
- Request-scoped security-context propagation into PostgreSQL transactions via transaction-local variables (SET LOCAL or verified equivalent).
- PostgreSQL Row-Level Security (RLS) integration ensuring pooled connections cannot leak identity across requests, with clean connection teardown and default-deny when unauthenticated.
- Shared audit hooks for sensitive operations (audit event emission without logging credentials or PII).
- Cloudflare R2 private object-storage abstraction (strictly private access, presigned URLs, metadata separated from object bytes, mock vs real distinction).
- Background worker bootstrap and task registration (retries, timeouts, idempotency, failure-handling conventions).
- Transactional outbox verification against physical schema without unapproved table creation.

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Request-Scoped Security Context | Authenticated user and role context representation | M1 | Dispatch R1 / Wave1 Group A |
| 2 | PostgreSQL RLS Transaction Propagation | SET LOCAL transaction context & pool reset safety | M1 | Dispatch R1 / Wave1 Group A |
| 3 | Default-Deny & Isolation Invariants | Missing context denial, zero cross-request leakage | M1 | Dispatch R1, R4 / Wave1 Group A |
| 4 | Shared Audit Hooks | Trigger on sensitive operations, sanitize PII/secrets | M1 | Dispatch R1 / Wave1 Group A |
| 5 | Cloudflare R2 Private Storage Abstraction | Upload, download, short-lived presigned URLs, private-only | M2 | Dispatch R2 / Wave1 Group A |
| 6 | Storage Metadata Separation | Metadata strictly separated from raw object bytes | M2 | Dispatch R2 / Wave1 Group A |
| 7 | Background Worker Bootstrap & Registry | Task registration, retry, timeout, idempotency, failure handling | M2 | Dispatch R3 / Wave1 Group A |
| 8 | Transactional Outbox Schema Inspection | Validate physical schema, report gaps without creating tables | M2 | Dispatch R3 / Wave1 Group A |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| 1 | M1_A05_Security_RLS_Audit | Request security context, SET LOCAL propagation, connection pool reset, audit hooks, pytest suite | none | IN_PROGRESS |
| 2 | M2_A06_Storage_Worker_Outbox | Cloudflare R2 private abstraction, presigned URLs, worker bootstrap, task registry, outbox physical validation, tests | M1 | PLANNED |

## Interface Contracts
### A05 (Security & RLS) ↔ Database Sessions
- Security context definition: `SecurityContext(user_id, roles, is_authenticated, ...)`
- Database transaction hook / context manager: sets PostgreSQL transaction-local configuration (`SET LOCAL app.current_user_id = ...`, `SET LOCAL app.current_user_roles = ...`).
- Pool listener: `reset_session_context` / teardown hook on connection return to pool.
- Audit hook: `record_audit_event(event_type, context, resource, payload)` filtering credentials/PII.

### A06 (Storage & Worker) ↔ Application
- Storage interface: `ObjectStorageClient` (`upload_file`, `download_file`, `generate_presigned_url`, `delete_file`).
- Worker task registry: `register_task`, task execution runner with retry and idempotency validation.
- Outbox schema check: inspect physical DB tables for outbox presence, raise or report gap if missing.
