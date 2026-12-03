# Project: PsychHub Phase 6 Wave 1 — Group D Integrated Specification Package

## Architecture
Group D designs the domain architecture, state lifecycles, and engineering specifications for:
1. **BE-WS07 Therapist–Client Engagement**: Relationship lifecycle (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`), authorization boundaries, unfinalized relationship-creation trigger alternatives, dynamic intake questionnaires, versioned consent records, client objectives co-viewing, administrative session summaries, follow-up activities, shared resources, engagement history. Strict boundaries: NO full EHR, NO psychotherapy process notes, NO guardian accounts/dashboards.
2. **BE-WS08 Availability, Booking & Scheduling**: Unified booking engine handling both direct booking and booking requests within a single cohesive system (`bookings` + `slot_reservations`). Concurrency double-booking prevention guaranteed by Phase 5 PostgreSQL `btree_gist` exclusion constraint (`ex_slot_reservations_no_overlap`). Parameterized rescheduling, cancellation windows, no-show handling. Strict lifecycle isolation: Booking != Payment != Session.
3. **BE-WS09 Live Sessions, Jitsi & Recording**: Session lifecycle (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`), cryptographically secure room naming, role-gated JWT provisioning (`moderator` / `participant`). Disabled-by-default recording with 4-tier consent model (participate, record, access, download) and dual affirmative grant enforced by DB trigger `trg_check_recording_consent`. Headless Jibri orchestration, Cloudflare R2 private storage (`psychhub-production-media`), zero video binaries in PostgreSQL. Fault-tolerance invariant: completed session validity is preserved if recording fails.

### Module & Boundary Architecture
```
[Client / Professional Frontend]
       │ (REST / JSON OpenAPI 3.1)
       ▼
[PsychHub API Layer] (StandardResponse[T], ErrorResponse RFC 7807)
  ├── Group B Auth & Profile Interceptor (JWT, RLS Context app.current_user_id, app.current_role)
  ├── WS07: Engagement & Intake Domain (client_professional_relationships, intake_submissions, consent_records)
  ├── WS08: Availability & Booking Domain (bookings, slot_reservations - GiST Exclude Constraint)
  └── WS09: Live Sessions & Telehealth Domain (sessions, video_meetings, meeting_participants, recording_consents, recordings)
       │                                     │
       ▼ (CloudEvents / Outbox)              ▼ (S3 Presigned Direct Upload / Download)
[Group E: Payment Obligations]         [Cloudflare R2 Private Bucket: psychhub-production-media]
[Group F: Notifications & Audit]
```

## Feature Inventory
Every feature from the Survey phase appears here with its assigned milestone:
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Relationship Lifecycle Management | 5-state machine (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`) with strict role-based transition controls | M1 | BE-WS07 / Survey |
| 2 | Relationship-Creation Trigger Decision | Architectural analysis of 4 trigger alternatives with tradeoffs, liability, and governance approval pathway | M1, M4 | BE-WS07 / Survey |
| 3 | Dynamic Intake Questionnaires | Dynamic form definitions, question types, validation, and submission handling | M1 | BE-WS07 / Survey |
| 4 | Versioned Informed Consent | Immutable version tracking, IP/timestamp capture, clinical consent vs telehealth consent separation | M1 | BE-WS07 / Survey |
| 5 | Client Objectives Co-Viewing | Collaborative treatment objectives co-viewable by client and therapist; no psychotherapy process notes | M1 | BE-WS07 / Survey |
| 6 | Administrative Session Summaries | High-level non-EHR administrative session notes and attendance records | M1 | BE-WS07 / Survey |
| 7 | Follow-up Activities & Shared Resources | Task assignments, educational psychoeducational materials sharing, client activity logs | M1 | BE-WS07 / Survey |
| 8 | Engagement Audit History | Append-only engagement timeline tracking all status transitions and sensitive document accesses | M1 | BE-WS07 / Survey |
| 9 | Professional Services & Working Hours | Service definitions, rates, consultation durations, weekly working hours & buffer intervals | M2 | BE-WS08 / Survey |
| 10 | Unified Booking Engine | Single booking pipeline managing both instant direct bookings and professional-negotiated booking requests | M2 | BE-WS08 / Survey |
| 11 | Slot Reservation Engine | 15-minute temporary reservation holds on `slot_reservations` with TTL auto-expiration | M2 | BE-WS08 / Survey |
| 12 | Concurrency Double-Booking Prevention | Engine-level conflict detection using Phase 5 PostgreSQL `ex_slot_reservations_no_overlap` (`btree_gist`) | M2, M4 | BE-WS08 / Survey |
| 13 | Booking Negotiation Workflow | Professional acceptance, rejection, alternative time proposals, and client counter-acceptance | M2 | BE-WS08 / Survey |
| 14 | Rescheduling & Cancellation Protocols | Rescheduling window checks, cancellation reason recording, slot release, policy-hook hooks | M2 | BE-WS08 / Survey |
| 15 | No-Show Handling | Post-session attendance marking and no-show recording without inventing financial penalties | M2 | BE-WS08 / Survey |
| 16 | Tripartite Lifecycle Decoupling | Complete separation of Booking lifecycle, Payment lifecycle, and Session lifecycle | M2, M4 | BE-WS08 / Survey |
| 17 | Session State Lifecycle | 6-state clinical consultation lifecycle (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`) | M3 | BE-WS09 / Survey |
| 18 | Jitsi Meet Provisioning & Security | Cryptographically secure room names, role-gated JWT generation (`moderator` vs `participant`), token expiration | M3 | BE-WS09 / Survey |
| 19 | 4-Tier Informed Recording Consent | Distinct permissions: participate, record, access, download. Explicit dual affirmative grant required | M3 | BE-WS09 / Survey |
| 20 | DB-Level Consent Enforcement Trigger | Integration with Phase 5 `trg_check_recording_consent` blocking recording inserts without prior consent | M3, M4 | BE-WS09 / Survey |
| 21 | Headless Jibri Recording Orchestration | Orchestration state machine for starting, monitoring, stopping Jibri recorder, handling recording errors | M3 | BE-WS09 / Survey |
| 22 | Cloudflare R2 Storage Architecture | Presigned PUT (upload) & GET (download) contracts, `storage_ref` metadata, zero PostgreSQL binaries | M3, M4 | BE-WS09 / Survey |
| 23 | Recording Fault-Tolerance Invariant | A completed session remains clinically valid if recording fails, aborts, or errors during upload | M3, M4 | BE-WS09 / Survey |
| 24 | API Endpoint Catalogue | Complete OpenAPI 3.1-aligned endpoint specifications across BE-WS07, BE-WS08, and BE-WS09 | M4 | R4 Deliverable 11 |
| 25 | Database Entity Mapping to Phase 5 | Explicit mapping of all Group D entities to Phase 5 PostgreSQL tables without duplicating logic | M4 | R4 Deliverable 12 |
| 26 | Authorization and Privacy Matrix | Role-based and relationship-scoped permission matrix, RLS context, safeguarding boundaries | M4 | R4 Deliverable 13 |
| 27 | Concurrency & Idempotency Test Scenarios | Rigorous test scenarios for double-booking, simultaneous holds, race conditions, idempotency keys | M4 | R4 Deliverable 14 |
| 28 | Failure & Recovery Scenarios | Exhaustive failure modes and recovery procedures (Jibri crash, R2 timeout, payment race, webhook retry) | M4 | R4 Deliverable 15 |
| 29 | Unresolved Decision Register | Formal register of open decisions (relationship-creation trigger DEC-D-01, policy hooks) | M4 | R4 Deliverable 16 |
| 30 | Acceptance Criteria & Compliance Matrix | Traceable acceptance criteria for all 17 deliverables, 8 mandatory restrictions, and Phase 5 integration | M4 | R4 Deliverable 17 |
| 31 | Independent QA Sign-Off | Comprehensive independent audit by Agent D07 with sign-off report before submission to Agent 00 | M5 | R5 / Agent D07 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | BE-WS07 Engagement, Intake & Consent | Deliverables 1, 4, 5 (Specs, Lifecycle diagram, Intake/Consent architecture) | Survey | DONE |
| M2 | BE-WS08 Availability, Booking & Concurrency | Deliverables 2, 6, 7 (Specs, Booking lifecycle diagram, Slot reservation architecture) | Survey | DONE |
| M3 | BE-WS09 Live Telehealth, Jitsi & Recording | Deliverables 3, 8, 9, 10 (Specs, Jitsi diagram, Jibri diagram, R2 storage contract) | Survey | DONE |
| M4 | Cross-Cutting Specifications & Registries | Deliverables 11, 12, 13, 14, 15, 16, 17 (API, DB mapping, Authz matrix, Concurrency, Failures, Decisions, AC) | M1, M2, M3 | DONE |
| M5 | Independent QA Audit & Package Consolidation | QA audit by Agent D07, Package Index README.md, final submission to Agent 00 | M4 | DONE |

## Interface Contracts

### WS07 ↔ WS08 (Relationship & Booking)
- `check_relationship_status(client_id: UUID, professional_profile_id: UUID) -> RelationshipStatus`
- Relationship can be established pre-booking or during first booking approval (governed by DEC-D-01).
- Direct booking checks whether professional accepts new clients.

### WS08 ↔ Group E (Booking & Payment)
- `create_booking_reservation(client_id, service_id, slot_range) -> (booking_id, reservation_id, expires_at)`
- Emit Outbox event: `booking.reserved` containing `booking_id`, `client_id`, `fee_amount`, `currency`.
- Group E creates `financial_obligations` with `target_type = 'booking'`, `target_id = booking_id`.
- On settlement, Group E emits `payment.fulfilled`.
- WS08 receives `payment.fulfilled`, transitions `bookings.status = 'confirmed'`, triggers `sessions` creation.

### WS08 ↔ WS09 (Booking & Live Session)
- On booking confirmation, WS08 invokes `provision_clinical_session(booking_id) -> session_id`.
- WS09 creates `sessions` entry (`session_status = 'scheduled'`) and initial `video_meetings` entry (`room_name = cryptographically_random_token`).
- Meeting join window opens $T - 10$ minutes before `start_time`.

### WS09 ↔ Group A (Recording & Storage)
- Jibri recorder requests presigned PUT URL: `request_recording_upload_url(session_id, mime_type, file_size) -> (upload_url, storage_ref)`.
- Client/therapist download request: `get_recording_download_url(session_id, user_id, purpose_reason) -> presigned_url (TTL 15m)`. Emits `sensitive_access_events`.
- Zero binaries stored in PostgreSQL.

## Code Layout
All deliverables are authored as comprehensive, production-grade engineering Markdown specifications in:
`docs/specifications/wave1_group_d/`
- `be_ws07_therapist_client_engagement_spec.md` (Deliverable 1)
- `be_ws08_availability_booking_scheduling_spec.md` (Deliverable 2)
- `be_ws09_live_sessions_jitsi_recording_spec.md` (Deliverable 3)
- `therapist_client_relationship_lifecycle_diagram.md` (Deliverable 4)
- `intake_and_consent_architecture.md` (Deliverable 5)
- `booking_lifecycle_diagram.md` (Deliverable 6)
- `availability_and_slot_reservation_architecture.md` (Deliverable 7)
- `jitsi_meeting_lifecycle_diagram.md` (Deliverable 8)
- `jibri_recording_lifecycle_diagram.md` (Deliverable 9)
- `r2_recording_storage_contract.md` (Deliverable 10)
- `api_endpoint_catalogue.md` (Deliverable 11)
- `database_entity_mapping_phase5.md` (Deliverable 12)
- `authorization_and_privacy_matrix.md` (Deliverable 13)
- `concurrency_and_idempotency_test_scenarios.md` (Deliverable 14)
- `failure_and_recovery_scenarios.md` (Deliverable 15)
- `unresolved_decision_register.md` (Deliverable 16)
- `acceptance_criteria.md` (Deliverable 17)
- `independent_qa_audit_report.md` (Agent D07 audit sign-off)
- `README.md` (Consolidated Group D Specification Package Index)
