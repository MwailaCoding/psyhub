## 2026-11-11T22:43:08Z
[Message] timestamp=2026-11-11T22:43:08Z sender=c1b7292d-af3a-465a-be26-dc7d9ac1ffc2 priority=MESSAGE_PRIORITY_HIGH content=You are worker_f_m2_impl.
Your working directory is c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2_impl.

MANDATORY FIRST STEP:
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md and c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen2\PROJECT.md.
Also read the 3 Explorer handoff reports before implementing:
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_1\handoff.md (Queues, claiming, actions blueprint)
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_2\handoff.md (Non-destructive programme suspension)
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3\handoff.md (Practice decoupling & non-clinical/financial guardrails)

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Scope & Task for Milestone M2 (Features 11–15: Moderation & Platform Governance):
1. Implementation files (exclusive write ownership):
   - `backend/app/modules/administration/moderation_service.py` (Core moderation domain service implementing case intake, claiming, decision actions, programme suspension/reinstatement, practice authorization suspension decoupling, and refund recommendation signal)
   - Update `backend/app/modules/administration/schemas.py` (Add M2 Pydantic schemas: ModerationCaseCreateRequest, ModerationActionCreateRequest, ModerationCaseDTO, ModerationCaseDetailDTO, ModerationActionDTO, ProgrammeSuspendRequest, PracticeSuspendRequest, RefundRecommendedSignal)
   - Update `backend/app/modules/administration/router.py` (Mount moderation endpoints under `/moderation/cases`, `/claim`, `/actions`, `/programmes/{id}/suspend`, `/professionals/{id}/suspend` with least-privilege route guards `require_admin_roles("content_moderator", "compliance_officer", "platform_admin")`, plus `/admin/` canonical alias router)
   - Update `backend/app/modules/administration/interfaces.py` and `__init__.py`
2. Test Suite:
   - Create comprehensive unit test suite: `backend/tests/unit/test_f02_moderation.py`
   - Test all 5 features:
     * F11: Content Moderation Queues across programme, lesson, resource, profile
     * F12: Moderation Assignment & Attributable Review Actions (`claim_case`, `under_review`, `approved`, `rejected`, `warn_issued`, `suspended`, `escalated`, reason codes, reviewer notes, timestamps)
     * F13: Non-Destructive Programme Suspension (unpublishing `publication_status='suspended'` while strictly preserving curriculum modules, lessons, display_order, and learner access continuity)
     * F14: Professional Practice Suspension Decoupling (`is_published=False`, `authorization_status='suspended'`, but user account `users.account_status='active'` preserved for learning and client therapy)
     * F15: Non-Clinical and Non-Financial Guardrails (prohibiting clinical diagnosis modification, prohibiting direct ledger tampering, emitting `RefundRecommendedSignal` for financial remedies)
3. Run tests using repository runner:
   `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\unit\test_f02_moderation.py -v`
   Ensure 100% PASS.
4. Verify zero regressions with E2E suite:
   `c:\Users\Ledisha\Desktop\PsychHub\database\venv\Scripts\pytest.exe backend\tests\e2e\test_group_f_e2e.py -v`
5. Write your complete handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2_impl\handoff.md` and message the orchestrator.
