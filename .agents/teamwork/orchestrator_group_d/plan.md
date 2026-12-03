# Plan — Group D Integrated Specification Package

## Goal
Deliver a comprehensive, production-grade integrated engineering specification package for Group D in `docs/specifications/wave1_group_d/`, covering BE-WS07, BE-WS08, and BE-WS09 across all 17 mandatory deliverables, fully verified by independent QA (Agent D07) with zero placeholder TODOs.

## Work Breakdown & Milestones

### Phase 0: Survey & Discovery (Explorers / Spec Miners)
- **Explorer D-Survey-1 (Phase 5 Models & Exclusion Constraints)**: Investigate existing SQLAlchemy models, database migrations, exclusion constraints (especially double-booking / slot reservation constraints), RLS policies, and database contracts in the workspace.
- **Explorer D-Survey-2 (Cross-Group Contracts & Upstream/Downstream Specs)**: Inspect specs and contracts from Group A (storage, R2, DB, API, security), Group B (identity, profiles, authz), Group E (payments, checkout, booking fulfilment boundaries), Group F (notifications, audit, safeguarding).
- **Explorer D-Survey-3 (Group D Domain Requirements & Boundaries)**: Deep analysis of BE-WS07, BE-WS08, BE-WS09 requirements, lifecycle separation (relationship vs booking vs payment vs session), recording permissions, mandatory restrictions.
- **Output**: Synthesized `PROJECT.md` with full architecture, feature inventory, module boundaries, and interface contracts.

### Phase 1: Milestone 1 — BE-WS07 (Relationship, Intake, Consent) & Architecture
- Deliverable 1: BE-WS07 Detailed Engineering Specification
- Deliverable 4: Therapist–Client Relationship Lifecycle Diagram
- Deliverable 5: Intake and Consent Architecture
- Covers: Relationship lifecycle (creation boundaries, pausing, closing, reopening), intake forms & submissions, versioned consent, client objectives, session summaries, follow-up activities, shared resources, engagement history, unfinalized relationship-creation trigger alternatives.

### Phase 2: Milestone 2 — BE-WS08 (Availability, Scheduling, Unified Booking) & Architecture
- Deliverable 2: BE-WS08 Detailed Engineering Specification
- Deliverable 6: Booking Lifecycle Diagram
- Deliverable 7: Availability and Slot Reservation Architecture
- Covers: Professional services and availability rules, unified direct booking and booking requests, acceptance/rejection, alternative time proposals, slot reservation concurrency with Phase 5 PostgreSQL exclusion constraint, rescheduling, cancellation, no-show handling, lifecycle isolation.

### Phase 3: Milestone 3 — BE-WS09 (Live Sessions, Jitsi, Recording, R2) & Architecture
- Deliverable 3: BE-WS09 Detailed Engineering Specification
- Deliverable 8: Jitsi Meeting Lifecycle Diagram
- Deliverable 9: Jibri Recording Lifecycle Diagram
- Deliverable 10: R2 Recording Storage Contract
- Covers: Session lifecycle, event handling, participant validation, Jitsi meeting provisioning/join authorization, disabled-by-default recording, separate consent permissions (participate, record, access, download), Jibri orchestration, R2 storage contract & access control, recording failure fault tolerance (completed session validity).

### Phase 4: Milestone 4 — Cross-Cutting Contracts, Matrices, Scenarios & Registry
- Deliverable 11: API Endpoint Catalogue (full OpenAPI-aligned specs for all endpoints)
- Deliverable 12: Database Entity Mapping to Phase 5 (explicit mapping to Phase 5 models, no duplicated logic)
- Deliverable 13: Authorization and Privacy Matrix (role-based, relationship-scoped, distinct permissions)
- Deliverable 14: Concurrency and Idempotency Test Scenarios (exclusion constraints, lock semantics, idempotency keys)
- Deliverable 15: Failure and Recovery Scenarios (recording failure, payment/booking race, Jitsi dropouts)
- Deliverable 16: Unresolved Decision Register (relationship creation trigger, policy decisions)
- Deliverable 17: Acceptance Criteria & Consolidated Package Summary

### Phase 5: Independent QA Sign-off & Verification (Agent D07)
- Independent QA audit of all 17 deliverables against completeness checklist, 8 mandatory restrictions, Phase 5 exclusion constraint integration, and zero-TODO standard.
- Gate check and sign-off report.
- Package submission to Agent 00.
