# DISPATCH — worker_f_m3

## Identity & Role
- Agent Name: `worker_f_m3`
- Type: `teamwork_worker`
- Working Directory: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m3\`
- Parent Orchestrator: `orchestrator_group_f_gen4` (f8d17b95-e523-4124-aaaf-28f3dadb4ffe)

## Authoritative Files
- User Request: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- Scope & Project Matrix: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen4\PROJECT.md`
- Explorer handoffs:
  - `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_1\handoff.md` (Support Ticketing, SLAs, Internal Notes Isolation)
  - `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_2\handoff.md` (Complaints, Disciplinary Sanctions, APP-01/APP-02 compliance)
  - `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_3\handoff.md` (Isolated Safeguarding Case Boundary, Air-Gapped Guards, Private Evidence, Blind Escalation, Immutable Timeline)

## Exclusive Write Ownership Files
- `backend/app/modules/administration/safeguarding_router.py`
- `backend/app/modules/administration/safeguarding_service.py`
- `backend/app/modules/administration/schemas.py`
- `backend/app/modules/administration/router.py`
- `backend/app/modules/administration/service.py`
- `backend/app/modules/administration/__init__.py`
- `backend/app/api/v1/api_router.py`
- `backend/tests/unit/test_f03_support_safeguarding.py`

## Mission: Milestone M3 Implementation & Verification (Features 16–25, R3)
Implement, integrate, and verify all runtime functionality for Milestone M3:
1. **Support Ticket Lifecycle & SLAs (Features 16–18)**:
   - Reference generator: `TICK-YYYYMMDD-XXXXXX` / `TCK-YYYYMMDD-XXXXXX`.
   - Dynamic SLA engine: `urgent` (4h), `high` (8h), `medium` (24h), `low` (48h).
   - Assignment to `support_agent` / `platform_admin`. State machine: `open -> in_progress -> awaiting_user -> resolved -> closed`. Transition to `resolved` mandates `resolution_notes`.
   - Internal notes isolation: `is_internal_note = True` messages are completely hidden from non-staff at query and serializer level; non-staff submitting `is_internal_note = True` receive HTTP 403 Forbidden. IDOR protection restricts non-staff to their own tickets.
2. **Complaints Intake & Disciplinary Sanctions (Features 19–20)**:
   - Complaint intake schemas, collision-resistant reference `CMP-YYYYMMDD-XXXXXX`.
   - Check constraint reconciliation (`submitted`, `under_review`, `escalated`, `resolved`, `dismissed`).
   - Investigation and sanctions: warning letters, practice suspension referrals (decoupled, APP-01), and financial refund recommendation signals (APP-02).
3. **Isolated Safeguarding Case Boundary & Air-Gap (Features 21–25)**:
   - Dedicated `safeguarding_router.py` and `safeguarding_service.py` mounted at `/api/v1/safeguarding/`.
   - Dedicated air-gapped guards: `require_safeguarding_lead` and `require_safeguarding_access` that strictly forbid `platform_admin` and `support_agent` from accessing safeguarding cases (HTTP 403).
   - RLS: `safeguarding_lead` has global platform visibility; `safeguarding_officer` has visibility only for cases assigned to them.
   - Private evidence metadata & R2 storage with short-lived presigned URLs and token stripping before sensitive-access logging.
   - Blind escalation protocol: atomic transaction redacting ticket description to `[REDACTED BY SAFEGUARDING COMPLIANCE]`, closing ticket, creating safeguarding case, placing `safeguarding_hold` retention hold, and withholding case ID from agent.
   - Immutable timeline events (`case_events`).
4. **Testing**:
   - Write comprehensive unit suite `backend/tests/unit/test_f03_support_safeguarding.py` covering all 10 features.
   - Run unit tests: `pytest backend/tests/unit/test_f03_support_safeguarding.py`
   - Run regression tests: `pytest backend/tests/unit/test_f01_admin_rbac.py backend/tests/unit/test_f02_moderation.py`
   - Run E2E tests: `pytest backend/tests/e2e/test_group_f_e2e.py`
5. **Handoff**:
   - Deliver `handoff.md` with complete documentation, test commands, and verbatim results.

## MANDATORY INTEGRITY WARNING
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.


## 2026-11-12T10:32:21Z
Received dispatch from parent f8d17b95-e523-4124-aaaf-28f3dadb4ffe:
Implement Features 16–25 across schemas.py, support ticketing in router/service, complaints in router/service, and air-gapped safeguarding in safeguarding_router.py and safeguarding_service.py.
Mount safeguarding_router in api_router.py and export it in administration/__init__.py.
Write and run tests in backend/tests/unit/test_f03_support_safeguarding.py.
Run regression tests across M1, M2, and E2E suites.
Verify zero defects, zero mocks, zero facades, and full APP-01/APP-02 compliance.
Document all results in c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m3\handoff.md, and send a completion message to the caller.
