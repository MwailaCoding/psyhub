## 2026-11-11T17:34:45Z
You are worker_f_m1, the implementation specialist for Milestone M1 (Administrative RBAC, Staff Management & Privilege Protection — Features 1–10) of PsychHub Phase 6 Batch 2 — Wave 8 (Group F).

## Working Directory
`c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m1\`
Write your progress, metadata, and handoff reports ONLY within your working directory.

## Authoritative User Request & Project Architecture
Read verbatim before starting work:
- Authoritative User Request: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- Master Project Architecture & Milestones: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\PROJECT.md`

## Input Explorer Findings & Specifications
Read and follow the concrete blueprints produced by the three technical exploration specialists:
1. RBAC & Staff Architecture: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_rbac_staff\m1_rbac_staff_report.md` and `handoff.md`
2. Settings & Announcements Blueprint: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m1_settings_announcements\m1_settings_announcements_report.md` and `handoff.md`
3. Exact Contract Specifications: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_m1_contracts\m1_contract_specifications.md` and `handoff.md`
4. Backend Survey: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_backend_survey\backend_survey_report.md`

## MANDATORY INTEGRITY WARNING
> DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

## Exclusive Write Ownership (Files You Own)
You have exclusive write ownership of these files (do NOT touch other group files outside this boundary):
- `backend/app/modules/administration/schemas.py` (CREATE: Pydantic request/response schemas for M1)
- `backend/app/modules/administration/service.py` (CREATE: AdministrationService implementing staff, settings, announcements, action logs)
- `backend/app/modules/administration/router.py` (MODIFY: All M1 route handlers under `/api/v1/administration`)
- `backend/app/modules/administration/interfaces.py` (UPDATE: Typed public interface contracts)
- `backend/app/modules/administration/__init__.py` (UPDATE: Exports)
- `backend/app/api/v1/api_router.py` (MODIFY: Mount `administration_router` with prefix `"/administration"`, tags `["Platform Operations & Staff Governance"]`)
- `backend/tests/unit/test_f01_admin_rbac.py` (CREATE: Exhaustive unit and integration test suite)
