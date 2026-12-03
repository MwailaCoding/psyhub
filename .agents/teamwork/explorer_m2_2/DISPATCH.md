## 2026-11-11T22:32:05Z
You are explorer_m2_2.
Your working directory is c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_2.

MANDATORY FIRST STEP:
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md and c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen2\PROJECT.md.

Scope:
Technical investigation for Milestone M2: Moderation & Platform Governance:
- Focus on Feature 13: Non-Destructive Programme Suspension
- Models: `Programme`, `ProgrammeModule`, `ModuleLesson`, `ModerationCase`, `ModerationAction`
- Existing module: `backend/app/modules/administration/`
- Authoritative specs: `docs/specifications/wave1_group_f/04_Professional_and_Programme_Moderation_Workflows.md`

Task:
1. Inspect how `Programme`, `ProgrammeModule`, `ModuleLesson` are defined in the database package (`psychhub_db.models.marketplace` or `models.learning`).
2. Investigate the non-destructive programme suspension invariant: `publication_status = 'suspended'`, slug unindexed/hidden from public, child modules and lessons strictly preserved with exact `display_order`, enrolled learners maintaining access.
3. Map out the service method and endpoint (e.g. `POST /api/v1/administration/moderation/programmes/{programme_id}/suspend` and `/reinstate`) and its audit logging to `administrative_actions`.
4. Define test assertions needed in `test_f02_moderation.py` to prove zero data erasure occurs.
5. Deliver an implementation recommendation report to c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_2\handoff.md and send a summary message to orchestrator.
Do NOT write or modify code.
