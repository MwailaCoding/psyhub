## 2026-11-11T17:01:08Z
Execute as Specialists G01 (API Contracts) & G02 (Database and Migrations) under G00 Independent QA and Release Verification for PsychHub Phase 6 Batch 2.

Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g01_g02_contracts_db\
Authoritative user request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Governance handoff & specifications: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g00_governance\handoff.md
Batch 1 closure records: c:\Users\Ledisha\Desktop\PsychHub\docs\closure\
Group F specs: c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_f\
Group D specs: c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_d\

## Mandatory Constraints:
- DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.
- You must NOT directly modify or patch implementation code in Group D or Group F modules instead of logging findings in the defect register.
- Use `progress.md` for continuous liveness heartbeat updates.
- Write your final report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g01_g02_contracts_db\handoff.md` and notify caller when done.

## Objectives:
1. G01 — API and Contract Verification (R2, VA-05, VA-06, VA-08):
   - Inspect API route registrations in `backend/app/api/api_router.py` and across all module routers:
     * Group D (Wave 7): Bookings, live sessions, Jitsi video room provisioning, Jibri recording.
     * Group F (Wave 8): Administrative RBAC, staff management, moderation queues, support tickets, complaints, safeguarding cases, event notifications, privacy requests, retention/legal holds.
   - Inspect schemas, Pydantic v2 validation, HTTP status codes, error responses (RFC 7807 problem details), pagination, sorting, OpenAPI docs.
   - Test authentication and authorization enforcement: verify protected endpoints reject unauthenticated requests, unauthorized staff roles receive HTTP 403, and administrative endpoints enforce server-side permissions.
   - Deliver an exhaustive API verification matrix identifying:
     * Registered endpoints vs specified endpoints.
     * Empty or placeholder routers (e.g., `backend/app/modules/administration/router.py`, `backend/app/modules/communication/router.py`).
     * Inconsistent response structures or error codes.
     * Missing authentication/authorization checks.

2. G02 — Database and Migration Verification (R3, VA-02, VA-03, VA-04, VA-14, VA-18):
   - Independently verify all 58 SQLAlchemy ORM models in `database/src/psychhub_db/models/`. Confirm schema ownership and that `backend/` creates zero duplicate models.
   - Verify foreign keys, unique constraints, check constraints, indexes, transaction boundaries, cascading behavior.
   - Inspect Alembic migration history in `database/alembic/versions/`: verify single-root history (`031e6e8c762e` to `e1a06b1e7c00`), single head, correct ordering, rollback/downgrade safety.
   - Verify database-level security:
     * Row-Level Security in `database/src/psychhub_db/security/apply_rls.py` across 5 forced tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`).
     * PL/pgSQL procedural triggers (`trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`, `trg_check_recording_consent`).
     * Role segregation (`db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`).
   - Run database unit and security test suites using the project pytest environment (`database\venv\Scripts\pytest.exe database/tests/unit/ database/tests/security/`).
   - Deliver a database and migration verification report.

3. Deliver a complete, rigorous handoff report `handoff.md` with:
   - Section 1: Executive Summary of API & Database State
   - Section 2: Complete API Verification Matrix (all Group D & Group F endpoints, statuses, discrepancies)
   - Section 3: Database Models & Schema Verification
   - Section 4: Alembic Migration & Rollback Audit
   - Section 5: Database Security (RLS, Triggers, Roles) Verification Results
   - Section 6: Identified Defects & Technical Discrepancies
