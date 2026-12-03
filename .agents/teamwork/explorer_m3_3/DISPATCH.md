# DISPATCH — explorer_m3_3

## Identity & Role
- Agent Name: `explorer_m3_3`
- Type: `teamwork_explorer`
- Working Directory: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_3\`
- Parent Orchestrator: `orchestrator_group_f_gen4` (f8d17b95-e523-4124-aaaf-28f3dadb4ffe)

## Authoritative Files
- User Request: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- Scope & Project Matrix: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen4\PROJECT.md`
- Existing specifications: `docs/specifications/wave1_group_f/` (Doc 06 Safeguarding, Doc 16 Test Scenarios)
- DB models: `psychhub_db/models/safeguarding.py`, `support.py`
- Existing backend code: `backend/app/modules/administration/`

## Mission: Technical Exploration for Milestone M3 — Isolated Safeguarding Case Boundary (Features 21–25)
Investigate the technical implementation requirements for:
1. Feature 21: Isolated Safeguarding Case Boundary:
   - Dedicated router: `backend/app/modules/administration/safeguarding_router.py` mounted at `/api/v1/safeguarding/`.
   - Dedicated service: `backend/app/modules/administration/safeguarding_service.py`.
   - Air-gapped access: Accessible EXCLUSIVELY to `safeguarding_lead` and `safeguarding_officer`.
   - General `platform_admin` and `support_agent` MUST receive HTTP 403 Forbidden with zero data disclosure.
2. Feature 22: Safeguarding RLS & Lead Oversight:
   - Row-level access rules: `safeguarding_lead` has global visibility across all safeguarding cases.
   - `safeguarding_officer` has visibility ONLY for cases assigned to them (`assigned_to_user_id == principal.id`).
   - Cross-client isolation: accessing a case for client X must never expose data for client Y.
3. Feature 23: Private Evidence Metadata & Storage:
   - Evidence metadata: SHA-256 hash, MIME type, file size, storage key in private R2 bucket.
   - Presigned URLs: Short-lived (max 15 mins), stripped of HMAC tokens before sensitive-access logging.
4. Feature 24: Blind Escalation Protocol:
   - Escalating a support ticket to safeguarding:
     - Automatically creates a new safeguarding case.
     - Redacts sensitive safeguarding narratives from the support ticket notes.
     - Withholds the new safeguarding case ID from the support agent (returns generic reference or redacted confirmation).
     - Places automatic legal/safeguarding retention hold on affected user records.
5. Feature 25: Immutable Safeguarding Event Timeline:
   - Chronological event append-only log (`case_events`).
   - Tamper prevention: events cannot be updated or deleted.
   - Crisis interventions, statutory escalation reporting (Childline 116 / Police / Medical emergency).

Deliver `handoff.md` with:
- DB models and schemas analysis.
- Air-gapped dependency guards (`require_safeguarding_lead`, `require_safeguarding_access`).
- Blind escalation sequence diagram and implementation strategy.
- Concrete recommendations for the implementation worker.


## 2026-11-12T09:46:19Z
You are explorer_m3_3.
Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_3\
Read your task assignment in c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_3\DISPATCH.md.
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md.
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen4\PROJECT.md.

Investigate isolated safeguarding case boundary, air-gapped router, dedicated role guards, RLS oversight, private evidence storage, blind escalation protocol, and immutable timelines (Features 21–25). Document your findings and recommendations in c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_3\handoff.md, and send a message when done.
