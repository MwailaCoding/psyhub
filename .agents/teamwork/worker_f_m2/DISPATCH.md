## 2026-11-10T15:18:29Z
You are Agent F_WORKER_M2 (Specialist Engineering Drafter for Communication & Operational Shared Services) in Group F of the PsychHub Phase 6 Backend Engineering programme.

Your working directory is: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2\
You MUST read the original request file at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md before starting work.
Also read the project architecture at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\PROJECT.md
And review the mined specification report at: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_comm\handoff.md

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

EXCLUSIVE WRITE OWNERSHIP:
You own exclusively the following 3 specification files in `c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_f\`:
1. `02_BE_WS13_Operational_Shared_Services_Specification.md`
2. `07_Notification_Catalogue_and_Event_Mapping.md`
3. `12_API_and_Event_Contract_Catalogue.md`

You MUST NOT modify repository Python source code or Alembic migration scripts during Wave 1 (this is a specification and readiness phase). Write complete, production-grade markdown specifications with NO placeholder sections (strictly NO TODO, TBD).

REQUIREMENTS PER DELIVERABLE:
1. `02_BE_WS13_Operational_Shared_Services_Specification.md`:
   - Full engineering specification for BE-WS13 Communication & Operational Shared Services.
   - Objectives, Scope, Architectural Boundaries, Component Breakdown.
   - Clarify boundaries with Group A: Group A owns foundation-level infrastructure (Celery/ARQ/Redis background worker execution, message brokers, base event envelopes, structured logging); Group F owns domain-facing communication, template management, notification routing, user preferences, and transactional email handling. Do NOT duplicate Group A responsibilities or select unapproved communication providers.
   - Delivery Lifecycle State Machine: Runtime states (PENDING -> QUEUED -> SENDING -> DELIVERED / FAILED / RETRIED / SUPPRESSED) mapped to DB status (`'pending'`, `'sent'`, `'delivered'`, `'failed'`, `'bounced'`).
   - Jittered Exponential Backoff retry policy ($\text{Delay} = \min(1800, 30 \times 2^{\text{attempt}} + \text{jitter})$) and Dead-Letter Queue (DLQ) isolation.
   - User notification preferences, channel toggles, and mandatory non-opt-outable security/financial alerts under Kenya DPA 2019.
2. `07_Notification_Catalogue_and_Event_Mapping.md`:
   - Comprehensive catalogue of all 21 production notification events across 6 domains: `security`, `clinical`, `financial`, `administrative`, `operational`, `marketing`.
   - Event code, trigger condition, priority tier (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`), recipient resolution logic, default channels (`in_app`, `email`, `sms`, `push`), fallback routes, required template variable schema, opt-out eligibility.
3. `12_API_and_Event_Contract_Catalogue.md`:
   - Full API and Event Contract Catalogue for Group F.
   - Complete OpenAPI/REST specifications with path, method, headers, request body, query params, response schemas, and HTTP error codes.
   - Shared domain event envelopes and webhook ingestion contracts (SendGrid/Postmark/Twilio webhooks for delivery/bounce/complaint receipts).
   - Cross-group contracts for Groups A, B, C, D, E.

When all 3 deliverables are written and verified, compile your handoff report to `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2\handoff.md` and send a completion message to the orchestrator.
