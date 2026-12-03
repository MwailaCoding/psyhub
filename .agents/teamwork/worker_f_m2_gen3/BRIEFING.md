# BRIEFING — 2026-11-11T23:06:00Z

## Mission
Implement Milestone M2 (Features 11–15, R2): Content moderation queues, claiming with concurrency protection, attributable reviewer actions, non-destructive programme suspension, decoupled practice suspension, and non-clinical/financial guardrails.

## 🔒 My Identity
- Archetype: worker
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2_gen3
- Original parent: 061a62cf-4909-4ed1-af6a-346e62557b27
- Milestone: M2 (Features 11-15, R2)

## 🔒 Key Constraints
- Integrity Mandate: Genuine implementation only, no hardcoded results, no dummy facades.
- File ownership: backend/app/modules/administration/moderation_service.py, backend/app/modules/administration/schemas.py, backend/app/modules/administration/router.py, backend/app/modules/administration/__init__.py, backend/tests/unit/test_f02_moderation.py.
- Canonical takedown alias: takedown_programme or unpublish on programme case -> publication_status='suspended', preserves hierarchy and enrolled learner access.
- Decoupled practice suspension: profile unpublish/suspension -> professional_profiles.is_published=False, users.account_status strictly active.
- Non-clinical/non-financial guardrails: No alteration of clinical notes/diagnoses/relationships (APP-01); no alteration of ledgers or refunds (APP-02); emit RefundRecommendedSignal for financial remedy.
- Row-level locking on claim_case (`with_for_update()`) to prevent race conditions.
- Audit logging: record in moderation_actions and administrative_actions.

## Current Parent
- Conversation ID: 061a62cf-4909-4ed1-af6a-346e62557b27
- Updated: not yet

## Task Summary
- **What to build**: Production moderation service, API endpoints, DTO schemas, and unit tests covering Features 11-15.
- **Success criteria**: Full unit test pass for `backend/tests/unit/test_f02_moderation.py`, regression test pass for `test_f01_admin_rbac.py`, and e2e test pass for `test_group_f_e2e.py`.
- **Interface contracts**: PROJECT.md, docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md, explorer handoffs.
- **Code layout**: `backend/app/modules/administration/`

## Change Tracker
- **Files modified**: [TBD]
- **Build status**: Pending
- **Pending issues**: None

## Quality Status
- **Build/test result**: Not run yet
- **Lint status**: 0
- **Tests added/modified**: TBD

## Loaded Skills
- None

## Key Decisions Made
- [TBD]

## Artifact Index
- [TBD]
