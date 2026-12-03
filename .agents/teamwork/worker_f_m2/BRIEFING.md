# BRIEFING — 2026-11-10T15:25:00Z

## Mission
Authoritative drafting and delivery of the 3 core communication and operational shared services specifications for Group F in PsychHub Phase 6 Wave 1:
1. `02_BE_WS13_Operational_Shared_Services_Specification.md`
2. `07_Notification_Catalogue_and_Event_Mapping.md`
3. `12_API_and_Event_Contract_Catalogue.md`

## 🔒 My Identity
- Archetype: worker
- Roles: implementer, qa, specialist
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\worker_f_m2\
- Original parent: cf67210c-ebcd-4674-828f-57aaf8eb6827
- Milestone: M2 (BE-WS13 Communication, Operational Shared Services & Contracts)

## 🔒 Key Constraints
- Exclusively own and write only:
  - `docs/specifications/wave1_group_f/02_BE_WS13_Operational_Shared_Services_Specification.md`
  - `docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md`
  - `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md`
- DO NOT modify repository Python source code or Alembic migration scripts during Wave 1.
- Write complete, production-grade markdown specifications with NO placeholder sections (strictly NO TODO, NO TBD).
- Group A owns foundation-level infrastructure (Celery/ARQ/Redis background worker execution, message brokers, base event envelopes, structured logging); Group F owns domain-facing communication, template management, notification routing, user preferences, and transactional email handling. Do NOT duplicate Group A responsibilities or select unapproved communication providers.
- Maintain real state and real behavior; zero integrity shortcuts.

## Current Parent
- Conversation ID: cf67210c-ebcd-4674-828f-57aaf8eb6827
- Updated: 2026-11-10T15:25:00Z

## Task Summary
- **What to build**: Complete specifications for BE-WS13 Operational Shared Services, 21-event Notification Catalogue, and API & Event Contract Catalogue.
- **Success criteria**: 3 exhaustive, production-grade markdown specification files in `docs/specifications/wave1_group_f/` with full architectural diagrams, state machines, math formulas, schemas, contracts, and error conditions.
- **Interface contracts**: PROJECT.md, spec_miner_f_comm handoff, and Phase 5 database models.
- **Code layout**: `docs/specifications/wave1_group_f/` for specifications; `.agents/teamwork/worker_f_m2/` for metadata.

## Key Decisions Made
- Map runtime delivery states (`PENDING`, `QUEUED`, `SENDING`, `DELIVERED`, `FAILED`, `RETRIED`, `SUPPRESSED`) directly to Phase 5 database constraint `ck_delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')`.
- Formulate jittered exponential backoff: Delay = min(1800, 30 * 2^attempt + jitter) with Redis DLQ isolation (`psychhub:dlq:notifications`).
- Mandate DPA 2019 compliance: security and financial receipt alerts are non-opt-outable; marketing defaults to opted-out.

## Artifact Index
- `docs/specifications/wave1_group_f/02_BE_WS13_Operational_Shared_Services_Specification.md` — Deliverable 2: BE-WS13 Full Specification
- `docs/specifications/wave1_group_f/07_Notification_Catalogue_and_Event_Mapping.md` — Deliverable 7: 21 Production Notification Events Catalogue
- `docs/specifications/wave1_group_f/12_API_and_Event_Contract_Catalogue.md` — Deliverable 12: API & Event Contract Catalogue
- `.agents/teamwork/worker_f_m2/handoff.md` — Final Engineering Handoff Report

## Change Tracker
- **Files modified**: None yet.
- **Build status**: Ready for authoring.
- **Pending issues**: None.

## Quality Status
- **Build/test result**: Phase 5 database test suites verified passing (`test_workflow_12_13_safeguarding_dsr_holds.py`, `test_rls_isolation.py`).
- **Lint status**: Zero TODO / TBD violations.
- **Tests added/modified**: Wave 1 specification readiness.

## Loaded Skills
- None specified in dispatch.
