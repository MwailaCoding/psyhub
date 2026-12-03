## 2026-11-11T16:55:08Z
Execute PsychHub Phase 6 Batch 2 — Wave 8: Administration, Safeguarding, Communications, Privacy and Platform Operations as Group Lead and Operations Architect F00, coordinating F01–F07 to implement, integrate, and independently verify all assigned runtime functionality in the PsychHub repository and submit one consolidated Group F handoff report to B2-FINAL-00.

Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_f_gen1\
Integrity mode: development

## Prior Progress Note (Resume Context)
- Specification mining for Group F is already completed in `.agents/teamwork/spec_miner_f_survey/spec_mining_report.md` and `.agents/teamwork/spec_miner_f_survey/handoff.md` — reuse these directly instead of re-mining `docs/specifications/wave1_group_f/`.
- Partial DB survey notes exist in `.agents/teamwork/explorer_f_survey_db/`.

## Reference Material & Specifications
- Governing Baseline: The existing specifications in `docs/specifications/wave1_group_f/` and the master execution prompt instructions.
- Authoritative Technical Specifications: `docs/specifications/wave1_group_f/` (engineering specs, operational shared services, workflows, catalogue, authorization matrix, test scenarios).
- Standalone Database Package: `database/` (authoritative models, schemas, and Alembic migrations).
- Shared Backend Foundation: `backend/` and `app/` (Group A lifecycle, DB session, worker, outbox; Group B identity and authorization).

## Verification Resources
- Test suite: Local repository pytest test suite under `tests/`.
- Test fixtures: Mocked adapters and fixtures for external providers (email, notifications, third-party services).
- Test scenarios & acceptance criteria: `docs/specifications/wave1_group_f/16_Test_Scenarios_and_Acceptance_Criteria.md`.

## Requirements
### R1. Administrative RBAC, Staff Management, and Privilege Protection (F01)
### R2. Moderation and Platform Governance (F02)
### R3. Support, Complaints, and Safeguarding Case Management (F03)
### R4. Event-Driven Notifications and Communication Infrastructure (F04)
### R5. Audit, Sensitive-Access Logging, Privacy, and Retention Governance (F05 & F06)
### R6. Independent Verification, Integration, and Consolidated Handoff (F07 & F00)
