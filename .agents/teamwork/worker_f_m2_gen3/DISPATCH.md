## 2026-11-11T23:05:19Z
You are worker_f_m2_gen3 (F02 Moderation Implementation Worker).
Your working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2_gen3
Project root: c:\Users\Ledisha\Desktop\PsychHub

## Authoritative Context & Scope
Read the following authoritative documents before modifying any code:
1. Authoritative User Request: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
2. Project Scope & Architecture: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen3\PROJECT.md
3. Completed Explorer Hand-offs:
   - c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_1\handoff.md (Queues, claiming, reason codes, attributable decisions)
   - c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_2\handoff.md (Non-destructive programme suspension & curriculum hierarchy preservation)
   - c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3\handoff.md (Decoupled practice suspension & non-clinical/financial guardrails)
4. Existing Specification: docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md

## Mandatory Integrity Warning
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

## Assigned Work (Milestone M2 — Features 11–15, R2)
1. **Feature 11: Content Moderation Queues**
   - Implement `ModerationService.create_case`, `list_cases`, `get_case_detail`, `get_case_history`, `list_actions`.
   - Validate target content existence (`programme`, `lesson`, `resource`, `profile`).
   - Generate collision-resistant unique case references (e.g. `MOD-YYYYMMDD-XXXX`).
   - Support queue filtering by status (`pending_review`, `under_review`, `approved`, `rejected`, `removed`), `content_type`, `content_id`, `search`, and date range.
2. **Feature 12: Moderation Assignment & Review**
   - Implement `claim_case` with row-level locking (`with_for_update()`) to prevent race conditions. Transition status to `under_review`. Record administrative audit entry (`claim_moderation_case`).
   - Implement `execute_action` with attributable reviewer decisions: `approve`, `reject`, `unpublish`, `warn`, `escalate`.
   - Enforce database check constraints on `action_type` and `status`.
   - Record immutable review actions in `moderation_actions` table with moderator user ID, timestamp, and reason. Record `administrative_actions` audit log.
3. **Feature 13: Non-Destructive Programme Suspension**
   - Canonical takedown alias: `takedown_programme` or executing `unpublish` on a `programme` case.
   - Sets `programme.publication_status = 'suspended'`.
   - Strictly preserves curriculum hierarchy: modules and lessons remain intact, display orders unaltered, enrolled learners retain access.
4. **Feature 14: Decoupled Professional Practice Suspension**
   - Executing `unpublish` or suspension on a `profile` case: sets `professional_profiles.is_published = False`.
   - Decoupled Invariant: `users.account_status` strictly remains `'active'`. Practitioner retains access to learner courses, client therapy, and historical billing.
5. **Feature 15: Non-Clinical & Non-Financial Guardrails**
   - Moderation actions CANNOT alter clinical notes, diagnoses, or therapist relationships (APP-01).
   - Moderation actions CANNOT alter financial ledgers or issue refund transactions (APP-02).
   - Emit `RefundRecommendedSignal` if financial remedy is recommended.

## Target Files (Write Ownership)
- `backend/app/modules/administration/moderation_service.py` (New file — complete production service)
- `backend/app/modules/administration/schemas.py` (Add moderation request/response DTOs)
- `backend/app/modules/administration/router.py` (Mount moderation endpoints under `/moderation/` guarded with `require_admin_roles("content_moderator", "compliance_officer", "platform_admin")`)
- `backend/app/modules/administration/__init__.py` (Export `moderation_service` and `ModerationService`)
- `backend/tests/unit/test_f02_moderation.py` (Comprehensive unit test suite)

## Verification Requirements
You MUST run the tests yourself and ensure 100% pass:
- Run: `& "database/venv/Scripts/pytest.exe" backend/tests/unit/test_f02_moderation.py -v`
- Run regression tests: `& "database/venv/Scripts/pytest.exe" backend/tests/unit/test_f01_admin_rbac.py -v`
- Run E2E tests: `& "database/venv/Scripts/pytest.exe" backend/tests/e2e/test_group_f_e2e.py -v`
(If python interpreter is needed, use `database/venv/Scripts/python.exe` or `database/venv/Scripts/pytest.exe`).
