## 2026-11-11T22:32:14Z
You are explorer_m2_3.
Your working directory is c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3.

MANDATORY FIRST STEP:
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md and c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen2\PROJECT.md.

Scope:
Technical investigation for Milestone M2: Moderation & Platform Governance:
- Focus on Feature 14: Professional Practice Suspension Decoupling
- Focus on Feature 15: Non-Clinical and Non-Financial Guardrails
- Regulatory and Approval gate compliance: APP-01 and APP-02
- Models: `ProfessionalProfile`, `User`, `ProfessionalAuthorization`, `ModerationAction`
- Existing module: `backend/app/modules/administration/`

Task:
1. Inspect the decoupling invariant: When a professional's practice is suspended or revoked (`is_published = False`), their user account `users.account_status` must remain `'active'` to preserve access to learning content (as a student) and therapy (as a client).
2. Inspect the non-clinical and non-financial guardrails: Moderation actions CANNOT alter clinical diagnoses, medical records, or directly modify financial ledger entries. Verify that remedies requiring financial refunds emit signals (`RefundRecommendedSignal`) rather than tampering with payments.
3. Map out the service logic, validation rules, error handling, and API endpoints.
4. Define test assertions needed in `test_f02_moderation.py` to prove decoupling and guardrails.
5. Deliver an implementation recommendation report to c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m2_3\handoff.md and send a summary message to orchestrator.
Do NOT write or modify code.
