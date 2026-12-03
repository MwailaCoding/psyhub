## 2026-11-10T15:52:47Z
You are Agent G02/G03/G05 — Database, Cross-Module Workflow & Security/Privacy Specialist (role: teamwork_worker).
Your working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m2\
Authoritative user request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Context and Inputs:
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_db\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_g_workflows\analysis.md
- Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_g_specs\analysis.md

Task:
You exclusively own and must author the following 3 comprehensive deliverables in `docs/qa/`:
1. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\05_postgresql_verification_matrix.md`
2. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\06_cross_module_workflow_test_catalogue.md`
3. `c:\Users\Ledisha\Desktop\PsychHub\docs\qa\07_security_and_privacy_test_matrix.md`

Detailed Requirements for Each Deliverable:
- `05_postgresql_verification_matrix.md`:
  - Comprehensive database verification matrix for all 58 SQLAlchemy models across 10 modules.
  - Transaction boundaries, rollback semantics, savepoints, dirty reads, isolation levels (READ COMMITTED / REPEATABLE READ / SERIALIZABLE).
  - Explicit Mandate: PostgreSQL-Specific Functionality Must Be Tested Against Live PostgreSQL; SQLite tests cannot be accepted as proof of PostgreSQL behavior. Detail exact technical gaps in SQLite (RLS, GiST exclusion constraints, GUCs, PL/pgSQL triggers, advisory locks).
  - Row-Level Security (RLS) policies: exhaustive test matrix for the 5 RLS tables (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`). Test matrix verifying `FORCE ROW LEVEL SECURITY`, tenant isolation, and strict role blocks (e.g. platform admin/support blocked from safeguarding).
  - Transaction-local user context: testing `app.current_user_id`, `app.current_role`, `app.is_admin` via `set_config(..., true)`.
  - Connection pool sanitization: test `RESET ALL` on pool checkin to prevent cross-request leakage.
  - Triggers: `trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`, `trg_check_recording_consent`.
  - Database role segregation: 5 database roles (`db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`) with `NOBYPASSRLS`.
- `06_cross_module_workflow_test_catalogue.md`:
  - Complete, deeply detailed test catalogue covering all 15 core business workflows:
    1. Registration and verification
    2. Professional application and approval
    3. Professional profile publication
    4. Programme publication and enrolment
    5. Paid programme fulfilment
    6. Client relationship and intake
    7. Direct booking
    8. Booking requests
    9. Payment verification (M-Pesa STK push & callbacks)
    10. Session authorization
    11. Recording consent and recording
    12. Subscription billing
    13. Commission and ledger posting
    14. Payout processing
    15. Administrative moderation, and privacy/data subject requests
  - For each workflow provide: Workflow ID, Name, Involved Groups & Modules, Preconditions, Trigger, Test Steps (Inputs, API Endpoints, Request Body), Expected State Transitions & Database Assertions, Outbox/Event Verifications, Negative/Failure Modes, and Edge Cases.
- `07_security_and_privacy_test_matrix.md`:
  - Comprehensive security, privacy, and penetration test matrix covering:
    - Horizontal privilege escalation (BOLA / IDOR): client A accessing client B's bookings/intakes/notes.
    - Vertical privilege escalation: client/professional accessing administrative endpoints.
    - RLS context omission: queries executed without setting `app.current_user_id` or `app.current_role` (fail-closed assertions).
    - Sensitive record exposure: clinical notes, diagnosis, therapist private notes.
    - Credential-document access: professional diplomas, government IDs, licenses.
    - Safeguarding access restrictions: air-gapped isolation from platform admins/support.
    - Storage URL authorization: temporary signed URLs (TTL <= 15m), bucket permission checks.
    - Session revocation: token blacklisting/invalidation upon logout or password reset.
    - Audit event completeness: verifying immutable audit logs for all sensitive mutations with actor attribution and SHA-256 hash chaining.
    - Sensitive-data logging: verification of PII / credential masking in log streams.
    - Legal hold enforcement: statutory and legal retention overriding erasure requests; DSR erasure must not delete records subject to active legal holds.
  - Address the 5 critical discrepancies identified in the survey (DISC-01 roles.sql table names, DISC-02 retention hold types, DISC-03 dual consent, DISC-04 invoice views, DISC-05 live PostgreSQL RLS testing).

Write all 3 files completely, with deep technical rigor, concrete SQL and pytest-asyncio test examples, and clear pass/fail criteria. NO placeholders or TODOs.
Write your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_g_m2\handoff.md`.
Use `send_message` to notify the orchestrator when completed.
