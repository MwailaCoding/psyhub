# BRIEFING — 2026-11-11T15:30:00Z

## Mission
Lead, coordinate, implement, integrate, and independently verify PsychHub Phase 6 Batch 2 — Wave 8: Administration, Safeguarding, Communications, Privacy, and Platform Operations as Group Lead and Operations Architect F00 across specialist tracks F01–F07, delivering a secure, auditable, compliant runtime platform and one consolidated Group F handoff report to B2-FINAL-00.

## 🔒 My Identity
- Archetype: teamwork_orchestrator
- Roles: orchestrator, user_liaison, human_reporter, successor
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f
- Original parent: parent
- Original parent conversation ID: f690561f-80cf-4ea7-84c8-1b1d35a975f0
- Current Role: Group Lead and Operations Architect F00 (Wave 8: Administration, Safeguarding, Communications, Privacy, Platform Operations)

## 🔒 My Workflow
- **Pattern**: Project
- **Scope document**: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f\PROJECT.md
1. **Survey (Phase 0)**: Dispatch 3 parallel survey agents (`spec_miner_f_survey`, `explorer_f_survey_db`, `explorer_f_survey_backend`) to map specifications in `docs/specifications/wave1_group_f/`, models in `database/`, and runtime/foundation in `backend/app/`.
2. **Decompose & Plan (Phase 1)**: Author `PROJECT.md` with complete Feature Inventory across R1–R6, interface contracts, and code layout.
3. **Dual Track Dispatch**:
   - Implementation Track: Decompose into modular milestones (Admin RBAC/Staff, Moderation, Support/Safeguarding isolation, Notifications/Outbox, Audit/Privacy/Retention).
   - E2E Testing Track: Design 4-tier opaque-box test suite against specifications, generating `TEST_INFRA.md` and `TEST_READY.md`.
4. **Milestone Iteration Loop**: Explorer -> Worker -> Reviewers (2) -> Challengers (2) -> Forensic Auditor (`teamwork_auditor`) -> Gate.
5. **Consolidation & Verification**: Coordinate F07 independent verification, verify APP-01 through APP-05 gate compliance, and assemble consolidated Group F handoff report covering Sections A through I for B2-FINAL-00.
- **Current phase**: 0 (Survey & Scope Mapping)
- **Current focus**: `spec_miner_f_survey` COMPLETED; awaiting `explorer_f_survey_db` and `explorer_f_survey_backend`.

## 🔒 Key Constraints
- NEVER write, modify, or create source code files directly.
- NEVER run build/test commands yourself — require workers to do so.
- NEVER investigate or explore the problem at the code level — dispatch Explorers for technical investigation.
- File editing tools restricted to .md state/metadata files in .agents/teamwork/ only.
- Adhere strictly to APP-02 approval restriction: do not activate unapproved commercial tariffs, commission percentages, or minimum payout thresholds in production; maintain transaction snapshots.
- Safaricom M-Pesa Daraja STK Push initiation and callback handling must validate result codes, receipts, and amounts.
- Duplicate callbacks and replay attempts must be intercepted and rejected idempotently without creating duplicate allocations or ledger postings.
- Provider secrets and credentials must remain isolated server-side. Testing must use mocked provider fixtures.
- Double-entry ledger postings strictly enforce zero-sum balance (sum of Debits equals sum of Credits).
- Posted ledger entries are immutable: updates and deletions are rejected, adjustments occur solely via explicit reversal transactions.
- All monetary amounts use decimal precision with explicit currency and zero binary floating-point arithmetic.
- Double-entry accounting invariants must hold across all transactions.
- Never treat a frontend redirect or unverified callback as proof of payment; never allocate a payment more than once.
- Fulfilment events (`payment.fulfilled`) are emitted only upon confirmed provider payment allocation. Group C & D depend on events without Group E mutating external domain models directly.
- Audit is a binary veto: FORENSIC AUDIT FAILURE causes unconditional milestone failure.
- Never reuse a subagent after it has delivered its handoff — always spawn fresh.
- Always include path to ORIGINAL_REQUEST.md in every subagent dispatch.
- **Group F Wave 8 Constraints**:
  - Consume Group A foundation (database sessions, outbox, workers, storage) and Group B identity/auth without introducing a parallel administrator identity or auth system.
  - Implement explicit administrative role definitions, permissions, server-side authorization enforcement, and default-deny access control across all administrative endpoints.
  - Staff suspension, deactivation, and session revocation take effect immediately and are enforced server-side.
  - Prevent unauthorized role escalation, self-assignment, and access using revoked or suspended accounts.
  - Ensure moderation does not automatically verify professional credentials, create therapist-client relationships, grant payment entitlements, or alter financial ledgers.
  - Maintain an isolated safeguarding case management boundary with explicit safeguarding permissions, restricted case and evidence access, cross-client isolation, and sensitive-access logging, completely separate from general support and administration. Ordinary support agents and general administrators must be denied access to safeguarding cases.
  - Notifications must consume domain events via Group A outbox and worker infrastructure without duplicate queues; enforce strict data minimization (exclude clinical info, safeguarding narratives, meeting tokens, passwords, financial data).
  - Implement shared audit event ingestion, sensitive-access logging, secret scrubbing, and integrity verification.
  - Implement data-subject request lifecycle (intake, identity verification, classification, review, decision, fulfilment, evidence recording, closure) respecting legal holds and approved retention periods without universal hard deletes.
  - Preserve approval gates APP-01 through APP-05 in safe disabled or restricted states.

## Current Parent
- Conversation ID: f690561f-80cf-4ea7-84c8-1b1d35a975f0
- Updated: 2026-11-11T15:16:29Z

## Key Decisions Made
- Initialized Group F Phase 6 Batch 2 Wave 8 leadership as F00.
- Phase 0 Survey: Dispatched 3 parallel survey specialists (`spec_miner_f_survey`, `explorer_f_survey_db`, `explorer_f_survey_backend`).
- `spec_miner_f_survey` delivered comprehensive mining report (`spec_mining_report.md`) covering all 17 specs, 40 features, and 28 edge cases.

## Team Roster
| Agent | Type | Work Item | Status | Conv ID |
|-------|------|-----------|--------|---------|
| spec_miner_f_survey | teamwork_spec_miner | Survey all 17 Group F specifications in docs/specifications/wave1_group_f/ | completed | 3e4643d3-3c12-4628-a1b8-7089bdb75e20 |
| explorer_f_survey_db | teamwork_explorer | Survey database/ models, migrations, constraints & RLS | in-progress | cf903c5b-ac08-4bf5-a07d-491a99541eef |
| explorer_f_survey_backend | teamwork_explorer | Survey backend/ app, routers, outbox, workers, tests | in-progress | 438ffe28-8c43-493a-94f2-032db4ce5eed |

## Succession Status
- Succession required: no
- Spawn count: 3 / 16
- Pending subagents: cf903c5b-ac08-4bf5-a07d-491a99541eef, 438ffe28-8c43-493a-94f2-032db4ce5eed
- Predecessor: none
- Successor: not yet spawned

## Active Timers
- Heartbeat cron: 81e88189-6483-4ef1-aaea-a5c0d84c18d4/task-62
- Safety timer: 81e88189-6483-4ef1-aaea-a5c0d84c18d4/task-70

## Artifact Index
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md — Authoritative user requests
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator\DISPATCH.md — Master dispatch instructions
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f\BRIEFING.md — Persistent working memory
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f\progress.md — Status & liveness heartbeat
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\spec_mining_report.md — 40-feature specification mining deliverable
- c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_survey\handoff.md — Spec miner handoff report
