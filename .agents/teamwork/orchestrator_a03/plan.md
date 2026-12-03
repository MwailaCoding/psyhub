# Plan — Specialist Agent A03: Database Integration & Session Provider

## Objective
Deliver production database session provider, request-scoped session lifecycle, transaction boundaries, rollback helpers, RLS coordination, documentation, and verification test suite integrating the independent `psychhub-db` package into the FastAPI backend.

## Milestones & Steps

### Milestone 1: Interface Inspection & Reporting to A00 (Requirement R1)
- [x] Review completed database package inspection report (`.agents/teamwork/explorer_a03_db_package/analysis.md`).
- [x] Review completed specification analysis (`.agents/teamwork/spec_miner_a03_specs/analysis.md`).
- [ ] Send formal interface inspection report to A00 (`1319a71f-6877-431f-bb78-0a1671ff9425`) before implementation, detailing:
  - Exact package location and layout (`database/src/psychhub_db`).
  - Public interfaces (`psychhub_db.core.*`).
  - Supported database initialization methods (Alembic out-of-band migrations via `db_migrator`, app connects via `db_app`, zero runtime DDL).
  - Outbox gap observation (`outbox_events` table does not exist in schema; no schema modifications).

### Milestone 2: Backend Architecture & Implementation Path Discovery
- [ ] Dispatch an Explorer to inspect the backend repository state (`backend/` or `src/psychhub_api/`), locating:
  - Exact package layout scaffolded by A01.
  - Dependencies, existing config/settings, and testing fixtures.
  - Target paths for database provider (`app/core/database/` or similar) and shared contracts (`app/core/contracts/database/`).

### Milestone 3: Database Session Provider & Transaction Helpers Implementation (Requirements R2, R3, R4)
- [ ] Dispatch a Worker to implement:
  - Backend database session provider: `get_db()`, `get_rls_db()`, `get_db_session()`, `get_async_db()`.
  - Transaction boundaries & helpers: `transaction_context()`, `@transactional` decorator, savepoint nesting (`begin_nested()`), read-only enforcement (`SET TRANSACTION READ ONLY;`).
  - Safe session cleanup in `finally:` blocks.
  - RLS context propagation coordinated with A05 (`AuthenticatedPrincipal`).
  - Connection pool lifecycle listeners (`on_connect`, `on_checkin` autocommit `RESET ALL` and GUC reset).
  - Shared contracts: `TransactionContextProtocol`, `DatabaseSessionProviderProtocol` in contracts catalog.
  - Invariants: ZERO ORM model duplication, ZERO migration history duplication, ZERO schema modifications.

### Milestone 4: Review, Challenge & Forensic Audit
- [ ] Dispatch 2 Reviewers independently to verify code quality, correctness, and architecture conformance.
- [ ] Dispatch 2 Challengers to test edge cases, transaction rollbacks, pool sanitization, and concurrent operations.
- [ ] Dispatch Forensic Auditor (`teamwork_auditor`) to verify zero integrity violations (no dummy facades, zero model duplication, zero migration duplication).

### Milestone 5: Verification & Testing Suite
- [ ] Worker runs full pytest test suite (100% pass rate).
- [ ] Verify unit and integration tests for session lifecycle, commit, rollback, savepoints, read-only mode, and RLS context injection.

### Milestone 6: Integration Documentation & Final Handoff (Requirement R5)
- [ ] Deliver domain module integration guide (`docs/database_integration_guide.md` or equivalent) detailing:
  - How domain modules in Groups B-F access database sessions.
  - Synchronous route handler convention with AnyIO worker threads.
  - Handling of PostgreSQL integrity constraints (`23P01`, double-entry ledger triggers, etc.).
  - Outbox transaction pattern.
- [ ] Deliver comprehensive handoff report to A00 (`1319a71f-6877-431f-bb78-0a1671ff9425`).
