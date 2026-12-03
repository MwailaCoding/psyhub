## 2026-11-10T15:38:03Z

You are Group D of the PsychHub Phase 6 Backend Engineering programme (Agent D00 — Group Lead / Domain Architect, Agent D01 — Client Relationships and Lifecycle, Agent D02 — Intake and Consent, Agent D03 — Availability and Scheduling, Agent D04 — Booking Requests and Direct Booking, Agent D05 — Jitsi Sessions and Participant Authorization, Agent D06 — Jibri Recording and R2 Integration, Agent D07 — Independent Security and Domain QA). Prepare integrated specifications for therapist-client relationships, intake, consent, availability, booking, live sessions and recording, keeping related lifecycles distinct and submitting a consolidated Group D specification package to Agent 00.

Integrity mode: development

## Requirements

### R1. BE-WS07 — Therapist–Client Engagement Specification
Design the complete engineering specification for therapist-client relationships:
- Therapist-client relationship lifecycle, creation and authorization boundaries, pausing and closing relationships, and reopening rules.
- Intake forms and submissions, versioned consent, client objectives, session summaries where appropriate, follow-up activities, shared resources, and engagement history.
- Detailed psychotherapy notes and full EHR functionality remain outside MVP scope.
- Do not finalize the unresolved relationship-creation trigger; document alternatives and required approval.

### R2. BE-WS08 — Availability, Booking & Scheduling Specification
Design the complete engineering specification for availability and scheduling:
- Professional services and availability rules.
- Direct booking and booking requests (one booking system handling both methods), professional acceptance and rejection, alternative time proposals, client response, and slot reservation.
- Double-booking prevention using the existing Phase 5 PostgreSQL exclusion constraint as part of the concurrency design (do not recreate database logic without approval).
- Rescheduling, cancellation, no-show handling, and booking history.
- Keep booking, payment and session lifecycles separate.

### R3. BE-WS09 — Live Sessions, Jitsi & Recording Specification
Design the complete engineering specification for live sessions and recording:
- Session lifecycle, authorization, event handling, participant validation, and Jitsi meeting provisioning and join authorization.
- Recording disabled by default, requiring explicit consent from all required participants before recording. Treat consent to participate, record, access, and download as separate permissions.
- Jibri recording orchestration, recording status tracking, private Cloudflare R2 recording storage, access control, and deletion rules.
- Recording failure must not automatically invalidate an otherwise completed session.

### R4. Consolidated Deliverables Package
Submit a consolidated Group D specification package to Agent 00 containing all 17 required deliverables:
1. BE-WS07 Detailed Engineering Specification
2. BE-WS08 Detailed Engineering Specification
3. BE-WS09 Detailed Engineering Specification
4. Therapist–Client Relationship Lifecycle Diagram
5. Intake and Consent Architecture
6. Booking Lifecycle Diagram
7. Availability and Slot Reservation Architecture
8. Jitsi Meeting Lifecycle Diagram
9. Jibri Recording Lifecycle Diagram
10. R2 Recording Storage Contract
11. API endpoint catalogue
12. Database entity mapping to Phase 5
13. Authorization and privacy matrix
14. Concurrency and idempotency test scenarios
15. Failure and recovery scenarios
16. Unresolved Decision Register
17. Acceptance criteria

### R5. Cross-Group Dependencies & Mandatory Restrictions
Coordinate with Group A (storage, database, API and security contracts), Group B (identity, professional profiles and authorization), Group E (payment status and booking fulfilment boundaries), and Group F (notifications, audit and safeguarding operations), publishing lifecycle and API contracts early.
The team must strictly adhere to all mandatory restrictions:
- Do not create guardian accounts or guardian dashboards.
- Do not turn the system into an EHR.
- Do not assume a programme purchase creates a therapeutic relationship.
- Do not assume a booking request creates a confirmed session.
- Do not merge payment, booking and session states.
- Do not record without explicit required consent.
- Do not store recording binaries in PostgreSQL.
- Do not invent retention, cancellation or no-show policies.
- Do not modify the repository during Wave 1.

## Acceptance Criteria

### Deliverable Completeness
- [ ] All 17 required deliverables are present in the consolidated specification package with zero placeholder TODOs.
- [ ] Database entity mappings explicitly trace to Phase 5 PostgreSQL models without duplicating database logic.
- [ ] Concurrency design incorporates the existing Phase 5 PostgreSQL exclusion constraint for double-booking prevention.
- [ ] Distinct lifecycles are documented for relationships, booking, payment, and sessions.
- [ ] Direct booking and booking requests are unified within a single booking architecture.

### Domain Integrity and Boundary Compliance
- [ ] Recording is disabled by default with distinct permissions for participation, recording, access, and download.
- [ ] Completed sessions remain valid if recording fails.
- [ ] No repository code is modified during Wave 1.
- [ ] No guardian accounts, guardian dashboards, or EHR functionality are introduced.
- [ ] Unresolved relationship-creation triggers and decisions are documented in the Unresolved Decision Register.

### Independent QA Sign-off
- [ ] Agent D07 conducts an independent QA audit against the completeness checklist verifying all 17 deliverables, adherence to all 8 mandatory restrictions, and Phase 5 exclusion constraint integration before submission to Agent 00.

---
Workspace and Environment Instructions:
- Your identity: Project Orchestrator (Group D Lead / Domain Architect)
- Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_d
- Original Request path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
- Maintain your plan.md, progress.md, and BRIEFING.md inside your working directory.
- Deliverables location: docs/specifications/wave1_group_d/


## 2026-11-10T17:29:16Z

You are Group D Successor Lead Orchestrator of the PsychHub Phase 6 Backend Engineering programme.
Working directory: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\orchestrator_group_d
Original request path: c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md
Deliverables directory: c:\Users\Ledisha\Desktop\PsychHub\docs\specifications\wave1_group_d

Please check progress.md in your working directory and continue Milestone 4 and Milestone 5 authoring and QA.
