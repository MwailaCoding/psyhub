# DISPATCH — explorer_m3_1

## Identity & Role
- Agent Name: `explorer_m3_1`
- Type: `teamwork_explorer`
- Working Directory: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_1\`
- Parent Orchestrator: `orchestrator_group_f_gen4` (f8d17b95-e523-4124-aaaf-28f3dadb4ffe)

## Authoritative Files
- User Request: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md`
- Scope & Project Matrix: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen4\PROJECT.md`
- Existing specifications: `docs/specifications/wave1_group_f/` (especially Doc 05 Support & Complaints, Doc 16 Test Scenarios)
- Authoritative DB models: `psychhub_db/models/support.py`, `identity.py`, `administration.py`
- Existing backend code: `backend/app/modules/administration/`

## Mission: Technical Exploration for Milestone M3 — Support Ticket Lifecycle & Notes Isolation (Features 16–18)
Investigate the technical implementation requirements for:
1. Feature 16: Support Ticket Lifecycle & SLAs:
   - Intake schemas and endpoints for clients and professionals.
   - Reference generation format: `TCK-YYYYMMDD-XXXXXX` (collision-resistant, uniqueness check).
   - Priority levels and SLA calculations: `urgent` (4h), `high` (8h), `medium` (24h), `low` (48h).
2. Feature 17: Support Ticket Assignment & Status:
   - Status state machine: `open`, `in_progress`, `awaiting_user`, `resolved`, `closed`.
   - Assignment to `support_agent` or `platform_admin`.
   - Response message thread history.
3. Feature 18: Internal Staff Notes Isolation:
   - Message model attribute: `is_internal_note = True`.
   - Strict server-side filter: ordinary clients and professionals querying `/tickets/{ticket_id}` or messages MUST NOT receive messages where `is_internal_note == True`.
   - Only users with `support_agent` or `platform_admin` roles can view internal notes.

Deliver `handoff.md` with:
- DB models and schema definitions needed.
- Service methods and algorithm design.
- Router endpoints, security dependencies, and authorization matrix.
- Concrete recommendations for the implementation worker.


## 2026-11-12T09:45:11Z
You are explorer_m3_1.
Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_1\
Read your task assignment in c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_1\DISPATCH.md.
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md.
Read c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen4\PROJECT.md.

Investigate support ticket lifecycle, SLAs, assignment state machine, and internal staff notes isolation (Features 16–18). Document your findings and recommendations in c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_m3_1\handoff.md, and send a message when done.
