# BRIEFING — 2026-11-12T10:35:00Z

## Mission
Implement, integrate, and verify Features 16–25 (Support Ticketing, Complaints, and Air-Gapped Safeguarding) for Milestone M3 (Wave 8 Group F).

## 🔒 My Identity
- Archetype: Specialist Engineering Drafter & QA
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m3\
- Original parent: cf67210c-ebcd-4674-828f-57aaf8eb6827
- Milestone: Wave 1 Group F Milestone 3 (Deliverables 08, 09, 10, 11, 13, 14)
- Current Archetype: Teamwork Worker (Implementer & QA)
- Current Parent: f8d17b95-e523-4124-aaaf-28f3dadb4ffe
- Current Milestone: Milestone M3 Implementation (Features 16–25)

## 🔒 Key Constraints
- Exclusive write ownership in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_f\`:
  1. `08_Audit_Event_Architecture.md`
  2. `09_Sensitive_Access_Logging_Specification.md`
  3. `10_Privacy_and_Data_Subject_Request_Lifecycle.md`
  4. `11_Retention_and_Legal_Hold_Specification.md`
  5. `13_Database_Entity_Mapping_to_Phase_5.md`
  6. `14_Authorization_Matrix.md`
- MUST NOT modify repository Python source code or Alembic migration scripts during Wave 1.
- Write complete, production-grade markdown specifications with NO placeholder sections (strictly NO TODO, TBD).
- Hash chaining stored in `metadata_json` ($H_i = \text{SHA-256}(H_{i-1} \parallel \dots)$).
- Sensitive access boundary: log metadata and justification, strictly exclude sensitive clinical answers, safeguarding narratives, raw credentials, presigned R2 tokens.
- DSR 30-day statutory resolution timeline under Kenya DPA 2019 Section 40 and GDPR Article 12(3).
- Retention schedule matrix harmonizing Kenyan clinical, tax, and child protection laws; holds strictly override erasure requests.
- Exhaustive mapping to Phase 5 models in `psychhub_db.models.administration` and `psychhub_db.models.audit`.
- Granular 8-role RBAC matrix with default-deny, no monolithic superadmin, explicit RLS context rules (`app.current_user_id`, `app.current_role`).
- [Milestone M3 Implementation Constraints]:
  - Exclusive write ownership files:
    * `backend/app/modules/administration/safeguarding_router.py`
    * `backend/app/modules/administration/safeguarding_service.py`
    * `backend/app/modules/administration/schemas.py`
    * `backend/app/modules/administration/router.py`
    * `backend/app/modules/administration/service.py`
    * `backend/app/modules/administration/__init__.py`
    * `backend/app/api/v1/api_router.py`
    * `backend/tests/unit/test_f03_support_safeguarding.py`
  - Zero tolerance for cheating, facades, dummy mocks, or hardcoded test returns.
  - APP-01 compliance: No automatic clinician verification or relationship creation.
  - APP-02 compliance: No direct ledger mutation; financial remedies emit RefundRecommendedSignal to Group E.
  - Safeguarding Air-Gap: platform_admin and general support staff strictly locked out (HTTP 403).
  - Row-Level Security: safeguarding_lead global visibility; safeguarding_officer assigned-only visibility.
  - Blind Escalation: ticket description sanitized to '[REDACTED BY SAFEGUARDING COMPLIANCE]', ticket closed, hold placed, case ID withheld from agent.

## Current Parent
- Conversation ID: f8d17b95-e523-4124-aaaf-28f3dadb4ffe
- Updated: 2026-11-12T10:35:00Z

## Task Summary
- **What to build**: Features 16–25 across schemas.py, support ticketing in router/service, complaints in router/service, air-gapped safeguarding in safeguarding_router.py & safeguarding_service.py, mounting safeguarding_router in api_router.py and administration/__init__.py, comprehensive unit test suite in test_f03_support_safeguarding.py.
- **Success criteria**: All M3 features fully implemented, all unit tests in test_f03 pass, regression tests across M1, M2, and E2E pass, zero defects.
- **Interface contracts**: PROJECT.md, DISPATCH.md, explorer handoff reports (m3_1, m3_2, m3_3).
- **Code layout**: backend/app/modules/administration/, backend/app/api/v1/api_router.py, backend/tests/unit/

## Key Decisions Made
- Use dedicated require_safeguarding_access and require_safeguarding_lead guards that strictly forbid platform_admin and support_agent to avoid the require_roles wildcard bypass flaw.
- Support both TICK- and TCK- reference formats with TICK- as primary default for existing test compatibility.
- Reconcile complaint status check constraints ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed') by mapping 'under_investigation' <-> 'under_review' and 'action_proposed' <-> 'escalated'.
- Blind escalation executes atomic multi-table transaction redacting ticket description, setting ticket status closed, inserting safeguarding case, placing active retention hold, and withholding case reference from the support agent response.

## Artifact Index
- `backend/app/modules/administration/safeguarding_router.py`
- `backend/app/modules/administration/safeguarding_service.py`
- `backend/app/modules/administration/schemas.py`
- `backend/app/modules/administration/router.py`
- `backend/app/modules/administration/service.py`
- `backend/app/modules/administration/__init__.py`
- `backend/app/api/v1/api_router.py`
- `backend/tests/unit/test_f03_support_safeguarding.py`
- `handoff.md`

## Change Tracker
- **Files modified**: None yet.
- **Build status**: Ready for implementation.
- **Pending issues**: None.

## Quality Status
- **Build/test result**: Not yet run on M3 changes.
- **Lint status**: Clean.
- **Tests added/modified**: Pending test_f03_support_safeguarding.py.

## Loaded Skills
- None specified.
