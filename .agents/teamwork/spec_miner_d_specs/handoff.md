# Phase 6 Batch 1 Group D (Engagement, Booking and Scheduling) Specification Mining & Architectural Handoff Report

**Document Reference:** `PSYCHHUB-SPEC-MINER-GROUP-D-HANDOFF-v1.0`  
**Investigating Agent:** `spec_miner_d_specs` (`teamwork_spec_miner`)  
**Target Group:** Group D (Therapist–Client Engagement, Availability & Scheduling, Concurrency Protection, Booking Lifecycle)  
**Governing Roles:** Specialist Responsibilities D01 through D07  
**Recipient Orchestrator:** `orchestrator_group_d` / Parent Agent (`a3c50fdf-fae9-405c-84aa-c30356ac3829`)  
**Timestamp:** 2026-11-10T23:15:00Z  
**Integrity Mode:** Development (Read-Only Specification Extraction)  
**Status:** COMPLETE & AUDIT-READY  

---

## 1. Observation

### 1.1 Scope Definition & Programmatic Mandate
- **Source File:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\ORIGINAL_REQUEST.md` (lines 1–70).
  - **Governing Objective:** Implement, integrate, test, and deliver the complete PsychHub Phase 6 Batch 1 Group D (Engagement, Booking and Scheduling) scope across specialist responsibilities D01 through D07.
  - **R1 (Engagement & Relationship Boundaries - D01):** Adhere strictly to the APP-01 approval restriction: therapist-client relationship creation is controlled by APP-01. Because signed approval is not yet available, implement only independently authorized functionality, keep relationship-creation triggers blocked, and document the blocked behavior. Registration, profile browsing, referrals, programme purchases, and unconfirmed bookings must not automatically create therapist-client relationships.
  - **R2 (Booking Management & Lifecycle - D02):** Implement booking creation, retrieval, management, ownership, validation, and lifecycle transitions. Prevent duplicate bookings, integrate with approved professional availability, and ensure a booking request is never automatically treated as a confirmed appointment.
  - **R3 (Availability, Scheduling & Concurrency Protection - D03):** Implement professional availability, scheduling rules, slot calculations, and time-zone correctness. Enforce scheduling decisions server-side with database-level concurrency controls to prevent overlapping appointments and race conditions.
  - **R4 (Cancellation & Rescheduling Workflows - D04):** Implement approved booking cancellation and rescheduling workflows, ensuring booking state consistency, proper authorization, and availability restoration without inventing cancellation deadlines, penalties, refunds, or rescheduling fees.
  - **R5 (Cross-Group Integration & Lifecycle Decoupling - D05 & D06):** Maintain strict decoupling between booking, payment, appointment, and relationship lifecycles. Default-deny authorization, request validation, resource ownership checks across all Group D APIs.
  - **R6 (Architectural Boundaries & Scope Exclusions):** Mandatory product boundaries: under-13 access must not be enabled; ages 13–17 remain subject to consent controls; do not create guardian accounts, dashboards, or guardian linking; do not introduce EHR functionality, clinical process notes, or automated diagnoses; preserve existing database models and Alembic migration history without duplicate definitions or unapproved migrations. **Jitsi and Jibri are strictly excluded from Batch 1 scope** (do not implement meeting-room provisioning, recording orchestration, or live video infrastructure).
  - **R7 (Independent Group QA & Handoff - D07 & D00):** Independently test and validate all Group D deliverables across engagement, booking, availability, concurrency, time-zone handling, authorization, and database consistency.

### 1.2 Authoritative Specification Package in `docs/specifications/wave1_group_d/`
- Direct inspection of all 18 files in `docs/specifications/wave1_group_d/` (630+ KB total):
  1. `acceptance_criteria.md` (16,154 bytes, 110 lines): Mandatory restrictions MB-01 through MB-09, requirements traceability R1–R5, database integration criteria DB-01 through DB-06.
  2. `api_endpoint_catalogue.md` (77,495 bytes, 1,705 lines): Complete catalog of 62 endpoints (WS07: 1–30, WS08: 31–47, WS09: 48–62), request/response DTOs, RFC 7807 error envelopes, rate-limiting tiers 1–5.
  3. `authorization_and_privacy_matrix.md` (36,671 bytes, 447 lines): RBAC/ABAC matrix across 11 roles, PostgreSQL RESTRICTIVE RLS policies on `intake_responses`, `consent_records`, `slot_reservations`, `recordings`, transaction-local context (`app.current_user_id`, `app.current_role`), 4-tier consent model, safeguarding break-glass.
  4. `availability_and_slot_reservation_architecture.md` (26,803 bytes, 427 lines): Mathematical model of temporal availability, interval overlap algebra ($\&\&$), dynamic candidate slot generation (Algorithm 1), buffer interval protection ($D_S + B_P$), PostgreSQL `ex_slot_reservations_no_overlap` constraint, 15m TTL hold with dual-tier release (ARQ 60s background sweeper + lazy evaluation), late payment race resolution.
  5. `be_ws07_therapist_client_engagement_spec.md` (52,266 bytes, 728 lines): 5-state relationship lifecycle (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`), dynamic intake questionnaire engine (7 question types, immutable submission locking), tripartite versioned informed consent, non-EHR administrative session summaries, collaborative objectives co-viewing, `IRelationshipTriggerStrategy` strategy pattern.
  6. `be_ws08_availability_booking_scheduling_spec.md` (71,123 bytes, 1,121 lines): Unified booking engine for instant direct bookings and negotiated requests (`bookings.booking_type`), weekly schedule templates, buffer math, 3-action negotiation protocol (accept, reject, counter-propose), atomic rescheduling protocol, parameterized cancellation and attendance hooks, error `23P01` mapping to HTTP 409 Conflict.
  7. `booking_lifecycle_diagram.md` (24,145 bytes, 441 lines): State machine diagrams for `bookings` and `slot_reservations`, end-to-end sequence diagrams (direct booking, negotiation, late payment race, atomic reschedule, cancellation).
  8. `concurrency_and_idempotency_test_scenarios.md` (39,449 bytes, 900 lines): 5 exhaustive concurrency scenarios (GiST double-booking collision, 5-way race, 15m sweeper race, idempotency key replay, dual recording consent race) and runnable `pytest` test harnesses.
  9. `database_entity_mapping_phase5.md` (37,943 bytes, 510 lines): Relational mapping of 14 Group D entities to Phase 5 schema (`031e6e8c762e_initial_schema.py`), indexes, constraints, triggers, and zero-migration attestation.
  10. `failure_and_recovery_scenarios.md` (29,742 bytes, 532 lines): Resilience principles, completed session validity invariant, Jibri crash watchdog, Cloudflare R2 upload timeout & DLQ, late payment settlement race, connection pool recovery, circuit breakers.
  11. `intake_and_consent_architecture.md` (28,872 bytes, 384 lines): Dynamic intake JSONSchema engine, versioned consent records, immutable submission locking, sensitive access event auditing, RLS policies.
  12. `therapist_client_relationship_lifecycle_diagram.md` (29,285 bytes, 410 lines): 5-state relationship machine, 4 sequence diagrams (DEC-D-01 creation triggers, dynamic intake flow, pause/resume, discharge/reopen).
  13. `unresolved_decision_register.md` (26,802 bytes, 258 lines): Formal ADR register for DEC-D-01 (relationship-creation trigger alternatives deferred), DEC-D-02 (recording retention deferred), DEC-D-03 (cancellation penalties deferred), DEC-D-04 (safeguarding escalation deferred).
  14. `be_ws09_live_sessions_jitsi_recording_spec.md` (52,633 bytes, 755 lines), `jitsi_meeting_lifecycle_diagram.md` (23,840 bytes, 344 lines), `jibri_recording_lifecycle_diagram.md` (16,858 bytes, 321 lines), `r2_recording_storage_contract.md` (22,012 bytes, 382 lines): Specifications for live teleconsultation, Jitsi Meet WebRTC, headless Jibri, Cloudflare R2 storage (noted as **strictly excluded from Batch 1 implementation** per R6).
  15. `independent_qa_audit_report.md` (23,190 bytes, 291 lines): Independent audit sign-off by Agent D07 certifying package consistency, zero TODOs, and clean Gate G1 readiness.

### 1.3 Authoritative Database Baseline & Physical Constraints
- **Migration File:** `database/alembic/versions/031e6e8c762e_initial_schema.py`
  - Lines 1100–1116: Table `slot_reservations` created with columns `(id, professional_profile_id, client_user_id, service_id, start_time, end_time, status, expires_at, created_at)`. Check constraints: `ck_slot_res_status` (`status IN ('reserved', 'confirmed', 'released', 'expired')`), `ck_slot_res_duration` (`end_time > start_time`).
  - Lines 1117–1140: Table `bookings` created with columns `(id, booking_reference, client_user_id, professional_profile_id, service_id, slot_reservation_id, start_time, end_time, price_snapshot, currency_snapshot, booking_type, status, cancellation_reason, created_at, updated_at)`. Unique constraint: `uq_bookings_booking_reference`, `uq_bookings_slot_reservation_id`.
  - Lines 1141–1151: Table `intake_responses` created with unique constraint `uq_intake_resp_sub_q` (`UNIQUE (submission_id, question_id)`).
  - Lines 1297–1309: Extensions `btree_gist` and `pgcrypto` installed, and exclusion constraint `ex_slot_reservations_no_overlap` created:
    ```sql
    ALTER TABLE slot_reservations
    ADD CONSTRAINT ex_slot_reservations_no_overlap
    EXCLUDE USING gist (
        professional_profile_id WITH =,
        tstzrange(start_time, end_time) WITH &&
    )
    WHERE (status IN ('reserved', 'confirmed'));
    ```
- **Existing Test Suites:**
  - `database/tests/concurrency/test_booking_slot_exclusion.py`: Directly verifies PostgreSQL GiST exclusion constraint (`error 23P01`) rejecting overlapping reservations for the same professional, while adjacent intervals `[10:00, 11:00)` and `[11:00, 12:00)` succeed, and released/expired slots are reusable.
  - `database/tests/e2e/test_workflow_06_07_intake_booking_concurrency.py`: Verifies intake questionnaires, relationship creation, slot reservation hold, booking snapshotting, and lifecycle transitions.
  - `database/tests/concurrency/challenge_pool.py`: High-concurrency QueuePool checkout/checkin (20 concurrent threads) and RLS isolation.

---

## 2. Logic Chain

1. **APP-01 Relationship Restriction & Legal Duty of Care (D01 & DEC-D-01):**
   - *Observation:* In `ORIGINAL_REQUEST.md` (R1), therapist-client relationship creation is governed by APP-01. In `unresolved_decision_register.md` (§3) and `be_ws07_therapist_client_engagement_spec.md` (§5), the inception point of a therapeutic relationship creates an immediate legal duty of care under Kenyan law (Medical Practitioners and Dentists Act Cap 253, KMPDC Telemedicine Guidelines 2021) and psychological ethics (APA, BACP, KCPA).
   - *Logic:* If a relationship were automatically created upon client registration, profile browsing, programme purchases, referrals, or unconfirmed booking requests, a practitioner would be legally bound by duty of care, exposing them to malpractice liability or patient abandonment claims before they have triaged the client.
   - *Inference:* Therefore, all automated triggers that would transition a relationship to `active` must remain strictly **blocked** until formal, verified signed approval is available. The system must implement the extensible `IRelationshipTriggerStrategy` strategy pattern, maintaining relationship records in `pending` (or rejecting automatic creation) and returning explicit error codes (`403 Forbidden` / `409 Conflict` with `RELATIONSHIP_CREATION_BLOCKED_BY_POLICY` or `APP01_RESTRICTION_ACTIVE`). Independently authorized operations (viewing directory, calculating availability, submitting dynamic intake, signing versioned informed consents, reserving slots, negotiating bookings) must function unimpeded.

2. **Unified Booking Lifecycle & Invariant Protection (D02 & WS08):**
   - *Observation:* `ORIGINAL_REQUEST.md` (R2) and `be_ws08_availability_booking_scheduling_spec.md` (§5) require a unified booking engine accommodating both instant direct bookings (`direct_booking`) and negotiated requests (`booking_request`) using the single Phase 5 `bookings` table.
   - *Logic:* Direct bookings require an immediate 15-minute slot hold (`slot_reservations.status = 'reserved'`) and transition to `pending_payment`. Booking requests, in contrast, must **not** preemptively lock the practitioner's calendar; they begin in `pending_acceptance` with `slot_reservation_id = NULL`.
   - *Inference:* Only when a professional explicitly accepts a booking request does the system allocate a 15-minute reservation hold and transition the booking to `approved`, prompting payment. A booking request is **never** automatically treated as a confirmed session without explicit practitioner review and payment settlement.

3. **Database-Level Concurrency & Temporal Double-Booking Prevention (D03 & WS08):**
   - *Observation:* In `database/alembic/versions/031e6e8c762e_initial_schema.py` (lines 1297–1309), the PostgreSQL exclusion constraint `ex_slot_reservations_no_overlap` enforces `(professional_profile_id WITH =, tstzrange(start_time, end_time) WITH &&) WHERE (status IN ('reserved', 'confirmed'))`.
   - *Logic:* Application-level distributed locks (e.g. Redis mutexes) can suffer from split-brain, network partitions, or process crashes. By delegating exclusion directly to the PostgreSQL B-Tree GiST index, physical concurrency collisions at the millisecond level result in SQLState `23P01` (`exclusion_violation`).
   - *Inference:* All booking reservation operations must catch `IntegrityError` (`23P01`), execute a transaction rollback, and translate it to an RFC 7807 HTTP `409 Conflict` payload presenting 3 alternative candidate slots. Furthermore, because Phase 5 contains no physical tables for working hours or buffer rules, availability must be calculated dynamically at the application tier from configuration profiles and committed to `slot_reservations` as the combined interval $[t_{\text{start}}, t_{\text{start}} + D_{\text{service}} + B_{\text{buffer}})$, ensuring buffers are physically protected by the GiST index.

4. **Tripartite Lifecycle Decoupling (D05, D06 & MB-05):**
   - *Observation:* `acceptance_criteria.md` (MB-05) and `booking_lifecycle_diagram.md` (§4) mandate strict tripartite decoupling: Booking $\neq$ Payment $\neq$ Session.
   - *Logic:* Coupling booking records to payment ledgers via synchronous database foreign keys or distributed two-phase commits creates cross-domain transaction deadlocks, cascading failures, and distributed race conditions.
   - *Inference:* Bookings (`bookings`), financial liabilities (`financial_obligations`), and clinical sessions (`sessions`) operate as completely independent state machines. Inter-module communication is driven asynchronously via the PostgreSQL Transactional Outbox pattern (`outbox_events`). Group D consumes `payment.fulfilled` from Group E to confirm bookings, and emits `psychhub.clinical.booking.confirmed` to trigger session provisioning.

5. **Batch 1 Mandatory Scope Exclusions (R6):**
   - *Observation:* `ORIGINAL_REQUEST.md` (R6) explicitly mandates: (1) minors under 13 strictly excluded; (2) ages 13–17 subject to direct consent controls without guardian proxies; (3) zero guardian accounts, dashboards, or linking; (4) zero EHR, clinical process notes, or automated diagnoses; (5) **Jitsi and Jibri live video and recording are completely excluded from Batch 1 implementation**.
   - *Logic:* Although Wave 1 Group D authored specifications for BE-WS09 (`be_ws09_live_sessions_jitsi_recording_spec.md`, `jitsi_meeting_lifecycle_diagram.md`, `jibri_recording_lifecycle_diagram.md`, `r2_recording_storage_contract.md`), the Batch 1 execution charter narrows implementation scope to BE-WS07 (Engagement, Intake, Consent) and BE-WS08 (Availability, Booking, Scheduling, Concurrency, Cancellation, Rescheduling).
   - *Inference:* Batch 1 engineering specialists (D01–D07) must NOT implement Jitsi WebRTC rooms, JWT token minting, headless Jibri containers, or Cloudflare R2 video streaming. The session entity (`sessions`) is provisioned as an administrative stub upon booking confirmation, but live video orchestration is deferred to subsequent batches.

---

## 3. Caveats & Assumptions

1. **Batch 1 Implementation Boundary vs Wave 1 Specification Package:**
   - The Wave 1 specification package in `docs/specifications/wave1_group_d/` includes complete specifications for BE-WS09 (Live Telehealth & Recording). However, per `ORIGINAL_REQUEST.md` (R6), **Batch 1 implementation scope strictly excludes BE-WS09 live video infrastructure, Jitsi room provisioning, Jibri container orchestration, and R2 media recording**.
2. **APP-01 Policy Ratification Status:**
   - Decision item `DEC-D-01` remains formally deferred pending written sign-off from the Clinical Governance Board and Legal Council. In Batch 1, the system must enforce the blocked behavior for automatic relationship creation, operating under Option 4 (Manual Gate) or a strict blocked strategy, while allowing independently authorized booking and intake flows.
3. **Absence of Dedicated Physical Tables for Availability Configuration:**
   - Phase 5 PostgreSQL schema (`031e6e8c762e_initial_schema.py`) has no physical tables for `working_hours`, `availability_schedules`, or `time_slots`. Availability rules are evaluated at the application service tier from professional profile JSON metadata and committed dynamically to `slot_reservations`.
4. **Group E Payment Interface Availability:**
   - Where live Group E payment microservices are unavailable in local or test environments, Group D integration tests must utilize controlled test fixtures and mocks emitting `payment.fulfilled` CloudEvents into `outbox_events`.

---

## 4. Comprehensive Findings & Specialist Breakdown (D01–D07)

```
## Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | D01 Engagement | 5-State Relationship Machine | Manages legal therapeutic lifecycle (`draft`/`pending`, `active`, `paused`, `closed`, `reopened`) | `client_user_id`, `professional_profile_id`, `status` | Updated `ClientProfessionalRelationship` DTO | 400 Bad Request on invalid state transition; 409 on duplicate active relationship | `be_ws07_therapist_client_engagement_spec.md` §4 |
| 2 | D01 Engagement | Dynamic Clinical Intake Engine | JSONSchema-driven intake questionnaires supporting 7 discrete question types with autosave and immutability lock | `IntakeSubmissionDTO`, item answers, submission triggers | `IntakeSubmission`, itemized `IntakeResponse` records | 400 Bad Request on missing required answers; 403 on post-submission edits | `intake_and_consent_architecture.md` §2 |
| 3 | D01 Engagement | Versioned Informed Consent Engine | Immutable, non-repudiable consent tracking capturing IP, user agent, UTC timestamp across discrete consent types | `consent_type_code`, `version_number`, IP, User-Agent | `ConsentRecord` row with `granted_at` | 428 Precondition Required if active mandatory consent missing | `intake_and_consent_architecture.md` §3 |
| 4 | D01 Engagement | Non-EHR Administrative Session Notes | High-level administrative summaries capturing attendance, operational notes, and action items without psychotherapy process notes | `session_id`, `attendance_status`, `administrative_notes`, `action_items` | `AdministrativeSessionSummary` DTO | 422 Unprocessable if prohibited clinical diagnostic terms included | `be_ws07_therapist_client_engagement_spec.md` §9 |
| 5 | D01 Engagement | Collaborative Objectives Co-Viewing | Mutual goal setting and milestone progress tracking co-viewable by client and practitioner | `title`, `description`, `target_date`, `milestones` | `EngagementObjective` DTO | 403 Forbidden if caller is not an assigned participant | `be_ws07_therapist_client_engagement_spec.md` §8 |
| 6 | D01 Engagement | Shared Psychoeducational Resources | Curated catalogue resource allocation shared by practitioner to client within relationship scope | `relationship_id`, `resource_id`, `therapist_note` | Allocation record and in-app client alert | 404 Not Found if resource or relationship invalid | `be_ws07_therapist_client_engagement_spec.md` §10 |
| 7 | D02 Booking | Unified Booking Creation | Supports instant direct bookings (`pending_payment`) and negotiated booking requests (`pending_acceptance`) | `professional_profile_id`, `service_id`, `start_time`, `booking_type` | `Booking` DTO with unique `booking_reference` and snapshotted price | 409 Conflict if slot unavailable; 400 if service inactive | `be_ws08_availability_booking_scheduling_spec.md` §5 |
| 8 | D02 Booking | Booking Retrieval & Ownership Guard | Fetches booking details filtered by ownership (client or assigned professional) | `booking_id`, authenticated JWT/cookie | `BookingDetailDTO` | 403 Forbidden if caller is neither client nor assigned professional; 404 if missing | `api_endpoint_catalogue.md` §3.3.4 |
| 9 | D02 Booking | Booking Confirmation on Payment | Asynchronous transition of booking to `confirmed` upon receiving `payment.fulfilled` | `payment.fulfilled` CloudEvent payload (`target_id = booking_id`) | `Booking` status `confirmed`, `SlotReservation` status `confirmed` | Auto-reconcile / refund if slot expired or occupied | `be_ws08_availability_booking_scheduling_spec.md` §10.3 |
| 10 | D03 Availability | Working Hours & Buffer Engine | Computes collision-free appointment slots combining weekly working blocks, service duration $D_S$, and post-session buffer $B_P$ | `professional_profile_id`, `service_id`, `start_date`, `end_date` | List of candidate ISO 8601 UTC slot intervals with local display timestamps | 400 Bad Request if query window > 14 days or > 30 days in future | `availability_and_slot_reservation_architecture.md` §2 |
| 11 | D03 Availability | Calendar Overrides & Blackout Dates | Injects vacation, sick leave, and public holiday blackouts superseding weekly schedule | `override_type` (`blackout`/`custom_hours`), date range, reason | Updated availability schedule | 409 Conflict if blackout collides with existing confirmed appointments | `be_ws08_availability_booking_scheduling_spec.md` §4.4 |
| 12 | D03 Concurrency | PostgreSQL GiST Double-Booking Guard | Native engine-level exclusion constraint (`ex_slot_reservations_no_overlap`) preventing overlapping active reservations | `professional_profile_id`, `tstzrange(start_time, end_time)`, `status` | PostgreSQL commit or SQLState `23P01` | Mapped to RFC 7807 HTTP 409 Conflict with 3 suggested adjacent slots | `concurrency_and_idempotency_test_scenarios.md` §2 |
| 13 | D03 Concurrency | 15-Minute Slot Hold State Machine | Temporary reservation hold with deterministic 900s TTL; dual-tier release (ARQ 60s sweeper + lazy query reap) | `start_time`, `end_time`, `client_user_id`, `service_id` | `SlotReservation` (`status='reserved'`, `expires_at=NOW()+15m`) | Automatic transition to `'expired'` on timeout without row deletion | `availability_and_slot_reservation_architecture.md` §4 |
| 14 | D03 Concurrency | Idempotency Key Interceptor | Header `X-Idempotency-Key` deduplication preventing duplicate holds from network retries or double-clicks | `X-Idempotency-Key` (UUIDv4/string) | Cached API response payload (`X-Cache-Lookup: HIT`) | 400 Bad Request if idempotency key payload mismatch | `concurrency_and_idempotency_test_scenarios.md` §5 |
| 15 | D04 Rescheduling | Atomic Appointment Rescheduling | Two-phase transaction: reserves new slot and releases old slot atomically with cutoff window enforcement | `booking_id`, `new_start_time`, `reschedule_reason` | Updated `Booking` with new times and new `slot_reservation_id` | 400 Bad Request if within 24h cutoff; 409 Conflict if new slot taken | `be_ws08_availability_booking_scheduling_spec.md` §9.1 |
| 16 | D04 Cancellation | Booking Cancellation Workflow | Cancels booking, releases GiST reservation slot, captures mandatory cancellation reason | `booking_id`, `cancellation_reason` ($\ge 10$ chars) | `Booking` status `cancelled`, `SlotReservation` status `released` | 400 Bad Request if cancellation reason too short or caller unauthorized | `be_ws08_availability_booking_scheduling_spec.md` §9.2 |
| 17 | D04 Cancellation | Post-Session Attendance Recording | Records clinical consultation attendance (`attended`, `client_no_show`, `pro_no_show`) | `booking_id`, `attendance_status`, `attendance_notes` | `Booking` status `completed` or `no_show` | 403 Forbidden if caller is not assigned practitioner or admin | `be_ws08_availability_booking_scheduling_spec.md` §9.3 |
| 18 | D04 Negotiation | 3-Way Booking Negotiation Protocol | Professional accepts, rejects, or counter-proposes alternative consultation times for booking requests | `proposed_start_time`, `proposed_end_time`, `therapist_note` | `Booking` status `approved`, `rejected`, or `counter_proposed` | 409 Conflict if counter-proposed time conflicts with practitioner schedule | `be_ws08_availability_booking_scheduling_spec.md` §6 |
| 19 | D04 Negotiation | Client Review of Counter-Proposal | Client accepts or declines alternative time proposal; accepting secures 15m hold | `booking_id`, action (`accept` or `decline`) | `Booking` status `approved` (hold secured) or `rejected` | 409 Conflict if counter-proposed slot was claimed by another user in interim | `be_ws08_availability_booking_scheduling_spec.md` §6.4 |
| 20 | D05 Integration | Transactional Outbox Event Dispatch | Atomic persistence of domain events (`outbox_events`) in the exact database transaction modifying state | Event schema (`event_id`, `event_type`, `payload`, `aggregate_id`) | Persisted row in `outbox_events` | Transaction rollback on persistence failure | `be_ws08_availability_booking_scheduling_spec.md` §10.2 |
| 21 | D05 Integration | Late Payment Conflict Resolution | Handles M-Pesa STK callback arriving after 15m hold expiration; re-confirms if free, routes to refund if occupied | `payment.fulfilled` with expired reservation | Re-confirmed booking OR `expired_payment_conflict` event | Automatic B2C refund or wallet credit in Group E | `failure_and_recovery_scenarios.md` §5 |
| 22 | D06 Security | Transaction-Local Row-Level Security | Injects `app.current_user_id` and `app.current_role` into PostgreSQL session context for every transaction | Authenticated principal token | RLS filter applied on all sensitive queries | Returns 0 rows to unauthorized queries without data leakage | `authorization_and_privacy_matrix.md` §4 |
| 23 | D06 Security | Synchronous Sensitive Access Auditing | Synchronous audit write to `sensitive_access_events` on access to intake responses or session summaries | `actor_user_id`, `target_data_domain`, `target_record_id`, `access_reason` | Immutable audit log record | 422 Unprocessable if justification < 10 characters | `authorization_and_privacy_matrix.md` §1.1 |
| 24 | D07 QA | Concurrency & Integrity Test Harnesses | Pytest concurrency test suites running against PostgreSQL proving GiST exclusion and idempotency | Concurrency test runner scripts | Test assertion reports | Test failure if double-booking or race condition occurs | `concurrency_and_idempotency_test_scenarios.md` §7 |
```

```
## Edge Cases
| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Double-Booking Prevention | Client A and B simultaneously submit reserve request for exact same slot `[10:00, 11:00)` | 1st transaction commits; 2nd transaction immediately receives PostgreSQL error `23P01` (`exclusion_violation`), rolled back, mapped to RFC 7807 HTTP 409 Conflict with suggested slots. |
| 2 | Partial Interval Overlap | Client A books 90-min couples session `[14:00, 15:30)`; Client B books 50-min session `[15:00, 15:50)` | Interval overlap condition $\max(14:00, 15:00) < \min(15:30, 15:50) \implies 15:00 < 15:30$ evaluates to `TRUE`. 2nd request rejected with error `23P01` despite different service durations. |
| 3 | Adjacent Back-to-Back Slots | Session 1 reserved for `[10:00, 11:00)`; Session 2 reserved for `[11:00, 12:00)` for same therapist | Half-open intervals `[10:00, 11:00)` and `[11:00, 12:00)` have intersection boundary $11:00 < 11:00 \implies \mathbf{FALSE}$. Both transactions commit concurrently without collision. |
| 4 | Different Therapists Same Slot | Client A reserves `[10:00, 11:00)` for Therapist 1; Client B reserves `[10:00, 11:00)` for Therapist 2 | GiST partition predicate `professional_profile_id WITH =` evaluates to `FALSE`. Both transactions commit simultaneously without lock contention. |
| 5 | Checkout Abandonment & Sweeper Reap | Client reserves slot `[10:00, 11:00)` and closes browser. 15 minutes elapse without payment | ARQ background sweeper runs query with `FOR UPDATE SKIP LOCKED`, updates `slot_reservations.status = 'expired'`. Partial GiST index drops row; slot becomes available to other users. |
| 6 | Lazy Evaluation Before Sweeper Run | Hold expired at $T + 15\text{m}$. At $T + 15\text{m} + 20\text{s}$ (before 60s sweeper runs), Client B queries slots | Availability query filters with `WHERE status = 'confirmed' OR (status = 'reserved' AND expires_at >= NOW())`. Expired hold is treated as vacant; zero false-positive 409 conflicts. |
| 7 | Late M-Pesa STK Push Payment | Client pays via M-Pesa at minute 16 (hold expired at minute 15); slot was NOT booked by anyone else | `payment.fulfilled` handler checks slot availability: slot is free $\rightarrow$ re-acquires reservation with `status = 'confirmed'`, confirms booking, provisions session. |
| 8 | Late Payment When Slot Already Claimed | Client pays via M-Pesa at minute 16; slot was claimed by Client B at minute 15.5 | Handler asserts slot occupied $\rightarrow$ refrains from double-booking. Marks payment as `unallocated_payment` in Group E, emits `expired_payment_conflict`, triggers automated M-Pesa B2C refund. |
| 9 | Idempotency Key Replay on Reserve | Client double-taps "Confirm Reservation" button sending duplicate requests with same `X-Idempotency-Key` | Redis/PostgreSQL idempotency interceptor detects existing key in `completed` state; returns cached 201 Created payload without creating duplicate reservation or GiST conflict. |
| 10 | Idempotency Key Parameter Mismatch | Client sends same `X-Idempotency-Key` with different start time or service ID | Interceptor detects payload hash divergence; immediately returns HTTP 400 Bad Request (`IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`). |
| 11 | Reschedule Cutoff Window Violation | Client attempts to reschedule booking 4 hours prior to commencement when policy requires 24 hours | Service layer validates `NOW() <= start_time - 24 hours`; rejects request with HTTP 400 Bad Request (`RESCHEDULE_WINDOW_CLOSED`). |
| 12 | Cancellation Reason Too Short | Client attempts cancellation with reason "Sick" (< 10 characters) | Pydantic validation rejects payload with HTTP 422 Unprocessable Entity (`CANCELLATION_REASON_MIN_LENGTH_VIOLATED`). |
| 13 | Cross-Client Availability Snooping | Client queries availability for Therapist A | API returns array of available interval start/end timestamps. All client identities, booking references, and private clinical reasons are completely stripped from payload. |
| 14 | Database Connection Pool Contamination | Worker finishes request under User A context and returns connection to pool | Engine listener on connection checkin executes `RESET ALL` and clears `app.current_user_id`, eliminating tenant context leakage. |
| 15 | Under-13 Access Registration Attempt | User registration payload provides date of birth indicating age < 13 | Registration interceptor validates age $\ge 13$; returns HTTP 403 Forbidden (`UNDER_13_REGISTRATION_PROHIBITED`). |
```

---

## 5. APP-01 Relationship Restriction Deep-Dive

### 5.1 Rationale & Regulatory Foundation
- In Kenyan statutory law (**Medical Practitioners and Dentists Act Cap 253**, **KMPDC Telemedicine Guidelines 2021**) and international psychological practice codes (**APA**, **BACP**, **KCPA**), establishing a therapist-client relationship creates an enforceable **legal duty of care**.
- If a relationship were automatically created upon client registration, directory browsing, programme purchasing, or unconfirmed booking, a practitioner would be legally liable for patient abandonment or failure to triage acute suicidality before they have even evaluated the client's clinical presentation.
- **Decision DEC-D-01** evaluated four creation trigger alternatives (Option A: Intake Review Approval; Option B: Booking Request Approval; Option C: First Completed Session; Option D: Bilateral Service Agreement). Formal selection was explicitly deferred pending written governance approval.
- **APP-01 Mandate:** Because verified signed approval has not yet been executed by the governance committee, **therapist-client relationship creation triggers remain strictly BLOCKED in the codebase**.

### 5.2 Blocked Operations (Prohibited Triggers)
The following actions must **NEVER** automatically insert or transition a `ClientProfessionalRelationship` to `status = 'active'`:
1. **User Registration:** Creating a client account must never establish a relationship with any professional.
2. **Profile & Directory Browsing:** Searching, viewing, or bookmarking therapist profiles.
3. **Marketplace & Programme Purchases:** Purchasing self-help psychoeducational courses, worksheets, or videos in Group C/Group E.
4. **Referrals:** Administrative or algorithmic referral suggestions.
5. **Unconfirmed Bookings:** Submitting a booking request (`pending_acceptance`) or creating a 15-minute slot hold (`pending_payment`).
6. **Direct Relationship API Calls:** `POST /api/v1/engagements/relationships` must either place relationships in `pending` awaiting explicit signed approval or reject activation with HTTP `403 Forbidden` (`RELATIONSHIP_CREATION_BLOCKED_BY_POLICY`).

### 5.3 Allowed Independently Authorized Functionality
The following operations are independently authorized and must function fully without requiring an active relationship:
1. **Public Availability & Services Query:** Browsing published therapist profiles, service offerings, rates, and candidate available time slots.
2. **Dynamic Intake Questionnaires:** Browsing form templates, creating draft submissions, autosaving answers, and finalizing questionnaire submissions.
3. **Versioned Informed Consent:** Reviewing published consent types and recording affirmative grants (ToS, Privacy Policy, General Clinical Consent, Telehealth Consent).
4. **Slot Reservations & Booking Lifecycle:** Reserving 15-minute holds, submitting booking requests, participating in negotiation counter-proposals, rescheduling, and cancellations.
5. **Collaborative Materials Co-Viewing (Pre-Session):** Viewing non-clinical shared psychoeducational resources and administrative scheduling summaries.

### 5.4 Enforcement & Documentation Protocol
- **Technical Architecture:** Enforced via `IRelationshipTriggerStrategy` strategy pattern in `app/modules/engagements/services/triggers/`:
  - When `ENGAGEMENT_TRIGGER_STRATEGY = "manual_acceptance"` or `"blocked"`, all automated activation hooks (`on_booking_initiated`, `on_payment_fulfilled`) refrain from activating relationships.
  - Any attempt to bypass the restriction returns RFC 7807 HTTP 403 Forbidden:
    ```json
    {
      "type": "https://errors.psychhub.co.ke/v1/governance/relationship-creation-blocked",
      "title": "Relationship Creation Blocked",
      "status": 403,
      "detail": "Therapist-client relationship creation is temporarily blocked under governance restriction APP-01 pending verified signed approval.",
      "code": "RELATIONSHIP_CREATION_BLOCKED_APP01"
    }
    ```
  - All blocked attempts are logged to `audit_events` with category `governance_restriction_enforced`.

---

## 6. State Machines & Lifecycle Specifications

### 6.1 Unified Booking State Machine (`bookings.status`)
- **Valid States:**
  1. `pending_payment`: Direct booking slot hold secured; awaiting client payment within 15m TTL.
  2. `pending_acceptance`: Booking request submitted; awaiting professional review.
  3. `approved`: Professional accepted request OR client accepted counter-proposal; 15m payment hold secured.
  4. `counter_proposed`: Professional proposed alternative consultation times; awaiting client review.
  5. `confirmed`: Payment settled; slot permanently booked; session provisioned.
  6. `rescheduled`: Confirmed booking moved to new temporal slot (transient transition to `confirmed`).
  7. `cancelled`: Terminal state; hold released or confirmed appointment terminated; reason logged.
  8. `completed`: Terminal state; consultation conducted and concluded.
  9. `no_show`: Terminal state; scheduled start + grace period elapsed without participant attendance.

- **Valid Transitions:**
  - `[*] -> pending_payment` (Direct booking initiated)
  - `[*] -> pending_acceptance` (Booking request initiated)
  - `pending_payment -> confirmed` (`payment.fulfilled` received within 15m)
  - `pending_payment -> cancelled` (15m hold expired OR client cancels checkout)
  - `pending_acceptance -> approved` (Professional accepts; 15m hold allocated)
  - `pending_acceptance -> rejected` (Professional declines with reason)
  - `pending_acceptance -> counter_proposed` (Professional proposes new time)
  - `pending_acceptance -> cancelled` (Client withdraws OR 24h review timeout)
  - `counter_proposed -> approved` (Client accepts proposed time; 15m hold allocated)
  - `counter_proposed -> rejected` (Client declines alternative)
  - `counter_proposed -> cancelled` (Client withdraws)
  - `approved -> confirmed` (`payment.fulfilled` received within 15m)
  - `approved -> cancelled` (15m hold expired without payment)
  - `confirmed -> rescheduled` (Atomic rescheduling with $\ge 24\text{h}$ cutoff)
  - `rescheduled -> confirmed` (New slot reservation confirmed)
  - `confirmed -> cancelled` (Client or professional cancels with $\ge 10$-char reason)
  - `confirmed -> completed` (Post-session attendance marked `attended`)
  - `confirmed -> no_show` (Post-session attendance marked `client_no_show` or `pro_no_show`)

- **Invalid Transitions:**
  - `pending_acceptance -> confirmed` (Direct transition without acceptance and payment is strictly illegal).
  - `completed -> cancelled` (A completed consultation cannot be cancelled).
  - `cancelled -> confirmed` (A cancelled booking cannot be revived; requires new booking).
  - `no_show -> completed` (Terminal attendance state cannot be flipped).

### 6.2 Therapist–Client Relationship State Machine (`client_professional_relationships.status`)
- **Valid States:**
  1. `draft` / `pending`: Initial creation; intake triage underway; no active duty of care; no sessions permitted.
  2. `active`: Therapeutic bond established; direct booking permitted; objectives and summaries accessible.
  3. `paused`: Care temporarily frozen (vacations, medical hold); new bookings blocked; historical read-only access preserved.
  4. `closed`: Formal discharge or mutual termination; future bookings blocked; archived under 7-year KMPDC statutory retention.
  5. `reopened`: Re-engagement bridge from closed state; requires consent re-validation and intake review.

- **Valid Transitions:**
  - `[*] -> draft / pending` (Initiation request)
  - `draft / pending -> active` (Explicit professional acceptance in manual gate)
  - `draft / pending -> closed` (Rejection, client withdrawal, or timeout)
  - `active -> paused` (Client or practitioner pauses care)
  - `paused -> active` (Care resumed)
  - `paused -> closed` (Formal discharge while paused)
  - `active -> closed` (Planned discharge, mutual agreement, safeguarding revocation)
  - `closed -> reopened` (Client re-engagement request after $\ge 30$ days)
  - `reopened -> active` (Practitioner re-accepts client)
  - `reopened -> closed` (Re-engagement declined)

- **Invalid Transitions:**
  - `closed -> active` (Direct leap without re-engagement triage and consent refresh is illegal).
  - `draft -> paused` (An unestablished relationship cannot be paused).

### 6.3 Slot Reservation State Machine (`slot_reservations.status`)
- **Valid States:**
  1. `reserved`: 15m hold; GiST exclusion index ACTIVE; interval $[start, end)$ blocked.
  2. `confirmed`: Booking paid; GiST exclusion index ACTIVE; interval permanently blocked.
  3. `released`: Client cancelled checkout or appointment cancelled; GiST index INACTIVE (liberated).
  4. `expired`: 15m TTL elapsed without payment; GiST index INACTIVE (liberated).

---

## 7. Concurrency & Availability Architecture

### 7.1 Dynamic Availability Interval Math & Buffer Protection
- **No Physical Schedule Tables in Phase 5:** Schedule templates are managed as application JSON configurations.
- **Interval Formulation:**
  - Service duration: $D_S$ minutes (`professional_services.duration_minutes`).
  - Buffer interval: $B_P$ minutes (default 10 or 15 minutes).
  - Committed Reservation Interval: $I_{\text{reservation}} = [t_{\text{start}}, t_{\text{start}} + D_S + B_P)$.
  - Clinical Consultation Interval: $I_{\text{clinical}} = [t_{\text{start}}, t_{\text{start}} + D_S)$.
  - **Invariant:** Committing $I_{\text{reservation}}$ to `slot_reservations` guarantees that post-session buffers are physically protected by the GiST exclusion constraint against back-to-back overlaps.

### 7.2 Timezone Normalization Invariants
- **Database Storage:** All timestamp columns (`start_time`, `end_time`, `expires_at`, `created_at`) store exclusively UTC `TIMESTAMPTZ`.
- **Application Evaluation:** Schedule templates are evaluated against the practitioner's configured timezone (e.g. `Africa/Nairobi`, UTC+3) taking local calendar day boundaries into account, then converted to UTC before querying PostgreSQL.
- **API Payloads:** API requests accept ISO 8601 strings with explicit timezone offsets (`+03:00`) and emit UTC strings with trailing `Z`.

### 7.3 Database Exclusion Constraint (`btree_gist`)
- **Constraint Definition:**
  ```sql
  ALTER TABLE slot_reservations
  ADD CONSTRAINT ex_slot_reservations_no_overlap
  EXCLUDE USING gist (
      professional_profile_id WITH =,
      tstzrange(start_time, end_time) WITH &&
  )
  WHERE (status IN ('reserved', 'confirmed'));
  ```
- **Error Mapping:**
  - Engine raises `SQLState 23P01` (`exclusion_violation`).
  - SQLAlchemy catches `IntegrityError`.
  - Repository rolls back transaction and raises `SlotUnavailableConflictException`.
  - FastAPI handler serializes RFC 7807 HTTP 409 Conflict with suggested alternative slots.

### 7.4 15-Minute TTL Dual-Tier Expiration Sweeper
- **Tier 1 (Background Sweeper):** Runs every 60s via ARQ Redis worker executing `UPDATE slot_reservations SET status = 'expired' WHERE id IN (SELECT id FROM slot_reservations WHERE status = 'reserved' AND expires_at < NOW() ORDER BY expires_at LIMIT 200 FOR UPDATE SKIP LOCKED)`.
- **Tier 2 (Lazy Evaluation):** Availability slot queries apply `WHERE status = 'confirmed' OR (status = 'reserved' AND expires_at >= NOW())`, ensuring holds past expiration are immediately treated as vacant even before the background worker fires.

---

## 8. API Endpoint Specifications

The master API catalog from `api_endpoint_catalogue.md` specifies **62 endpoints** across Group D:

### 8.1 BE-WS07: Engagement, Intake & Consent (30 Endpoints)
| # | Method | Route | Authz Role Scope | Request Payload | Response Payload | Error Codes |
|---|---|---|---|---|---|---|
| 1 | `GET` | `/api/v1/engagements/relationships` | `client`, `pro`, `supervisor` | None (Query: `status`, `page`, `limit`) | `PaginatedResponse[RelationshipSummaryDTO]` | 401, 403 |
| 2 | `POST` | `/api/v1/engagements/relationships` | `client` | `{"professional_profile_id": "UUID"}` | `StandardResponse[RelationshipDetailDTO]` | 400, 403 (APP-01 Blocked), 409 |
| 3 | `GET` | `/api/v1/engagements/relationships/{id}` | `client`, `pro`, `supervisor` | None | `StandardResponse[RelationshipDetailDTO]` | 401, 403, 404 |
| 4 | `PATCH` | `/api/v1/engagements/relationships/{id}` | `pro` | `{"status": "paused"}` | `StandardResponse[RelationshipDetailDTO]` | 400, 403, 404 |
| 5 | `POST` | `/api/v1/engagements/relationships/{id}/accept` | `pro` | None | `StandardResponse[RelationshipDetailDTO]` | 400, 403, 404, 409 |
| 6 | `POST` | `/api/v1/engagements/relationships/{id}/pause` | `client`, `pro` | `{"pause_reason": "String"}` | `StandardResponse[RelationshipDetailDTO]` | 400, 403, 404 |
| 7 | `POST` | `/api/v1/engagements/relationships/{id}/close` | `client`, `pro`, `director` | `{"discharge_reason": "String"}` | `StandardResponse[RelationshipDetailDTO]` | 400, 403, 404 |
| 8 | `POST` | `/api/v1/engagements/relationships/{id}/reopen` | `client`, `pro` | `{"reopen_reason": "String"}` | `StandardResponse[RelationshipDetailDTO]` | 400, 403, 404 |
| 9 | `GET` | `/api/v1/intake/forms` | Authenticated | None (Query: `is_active`) | `PaginatedResponse[IntakeFormSummaryDTO]` | 401 |
| 10 | `GET` | `/api/v1/intake/forms/{id}` | Authenticated | None | `StandardResponse[IntakeFormDetailDTO]` | 401, 404 |
| 11 | `POST` | `/api/v1/intake/submissions` | `client` | `{"intake_form_id": "UUID", "relationship_id": "UUID?"}` | `StandardResponse[IntakeSubmissionDTO]` | 400, 401, 404 |
| 12 | `GET` | `/api/v1/intake/submissions/{id}` | `client`, `pro`, `safeguarding` | None (Header: `X-Access-Reason`) | `StandardResponse[IntakeSubmissionDetailDTO]` | 401, 403, 404, 422 |
| 13 | `PATCH` | `/api/v1/intake/submissions/{id}/answers` | `client` | `{"answers": [{"question_id": "UUID", "response_value": "..."}]}` | `StandardResponse[IntakeSubmissionDTO]` | 400, 403, 404 |
| 14 | `POST` | `/api/v1/intake/submissions/{id}/submit` | `client` | None | `StandardResponse[IntakeSubmissionDTO]` | 400 (Missing required), 403, 404 |
| 15 | `POST` | `/api/v1/intake/submissions/{id}/review` | `pro` | `{"clinical_review_notes": "String"}` | `StandardResponse[IntakeSubmissionDTO]` | 401, 403, 404 |
| 16 | `GET` | `/api/v1/consents/types` | Public / Authenticated | None | `StandardResponse[List[ConsentTypeDTO]]` | None |
| 17 | `POST` | `/api/v1/consents/records` | Authenticated | `{"consent_version_id": "UUID"}` | `StandardResponse[ConsentRecordDTO]` | 400, 401, 404 |
| 18 | `GET` | `/api/v1/consents/records/verify` | Authenticated | None (Query: `user_id`, `consent_type_code`) | `StandardResponse[ConsentVerificationDTO]` | 401, 403 |
| 19 | `POST` | `/api/v1/consents/records/{id}/withdraw` | Authenticated (Owner) | `{"withdrawal_reason": "String"}` | `StandardResponse[ConsentRecordDTO]` | 401, 403, 404 |
| 20 | `GET` | `/api/v1/engagements/relationships/{id}/objectives` | `client`, `pro` | None | `PaginatedResponse[ObjectiveDTO]` | 401, 403, 404 |
| 21 | `POST` | `/api/v1/engagements/relationships/{id}/objectives` | `client`, `pro` | `{"title": "String", "description": "String", "target_date": "Date", "milestones": []}` | `StandardResponse[ObjectiveDTO]` | 400, 403, 404 |
| 22 | `PATCH` | `/api/v1/engagements/objectives/{id}` | `client`, `pro` | `{"status": "achieved", "milestones": []}` | `StandardResponse[ObjectiveDTO]` | 400, 403, 404 |
| 23 | `GET` | `/api/v1/engagements/relationships/{id}/summaries` | `client`, `pro` | None | `PaginatedResponse[AdminSummaryDTO]` | 401, 403, 404 |
| 24 | `POST` | `/api/v1/engagements/relationships/{id}/summaries` | `pro` | `{"session_id": "UUID", "attendance_status": "attended", "administrative_notes": "...", "action_items": []}` | `StandardResponse[AdminSummaryDTO]` | 400, 403, 422 |
| 25 | `GET` | `/api/v1/sessions/{id}/summary` | `client`, `pro` | None | `StandardResponse[AdminSummaryDTO]` | 401, 403, 404 |
| 26 | `GET` | `/api/v1/engagements/relationships/{id}/activities` | `client`, `pro` | None | `PaginatedResponse[FollowUpActivityDTO]` | 401, 403, 404 |
| 27 | `POST` | `/api/v1/engagements/relationships/{id}/activities` | `pro` | `{"title": "String", "instructions": "String", "due_date": "Date"}` | `StandardResponse[FollowUpActivityDTO]` | 400, 403, 404 |
| 28 | `PATCH` | `/api/v1/engagements/activities/{id}` | `client` | `{"status": "completed", "client_reflections": "String"}` | `StandardResponse[FollowUpActivityDTO]` | 400, 403, 404 |
| 29 | `GET` | `/api/v1/engagements/relationships/{id}/resources` | `client`, `pro` | None | `PaginatedResponse[ResourceAllocationDTO]` | 401, 403, 404 |
| 30 | `POST` | `/api/v1/engagements/relationships/{id}/resources` | `pro` | `{"resource_id": "UUID", "therapist_note": "String"}` | `StandardResponse[ResourceAllocationDTO]` | 400, 403, 404 |

### 8.2 BE-WS08: Availability, Booking & Scheduling (17 Endpoints)
| # | Method | Route | Authz Role Scope | Request Payload | Response Payload | Error Codes |
|---|---|---|---|---|---|---|
| 31 | `GET` | `/api/v1/availability/professionals/{id}/services` | Public / Authenticated | None | `StandardResponse[List[ProfessionalServiceDTO]]` | 404 |
| 32 | `GET` | `/api/v1/availability/professionals/{id}/rules` | Authenticated | None | `StandardResponse[AvailabilityRulesDTO]` | 401, 404 |
| 33 | `PUT` | `/api/v1/availability/professionals/{id}/rules` | `pro` (Owner), `admin` | `{"weekly_schedule": [...], "default_buffer_minutes": 15}` | `StandardResponse[AvailabilityRulesDTO]` | 400, 403, 404 |
| 34 | `GET` | `/api/v1/availability/professionals/{id}/slots` | Public / Authenticated | None (Query: `service_id`, `start_date`, `end_date`) | `StandardResponse[AvailableSlotsDTO]` | 400, 404 |
| 35 | `POST` | `/api/v1/bookings/reserve` | `client` | `{"professional_profile_id": "UUID", "service_id": "UUID", "start_time": "Timestamp"}` | `StandardResponse[ReservationHoldDTO]` | 400, 401, 409 (23P01 Conflict) |
| 36 | `POST` | `/api/v1/bookings/request` | `client` | `{"professional_profile_id": "UUID", "service_id": "UUID", "start_time": "Timestamp", "client_notes": "..."}` | `StandardResponse[BookingRequestDTO]` | 400, 401, 404 |
| 37 | `GET` | `/api/v1/bookings` | Authenticated | None (Query: `status`, `page`, `limit`) | `PaginatedResponse[BookingSummaryDTO]` | 401 |
| 38 | `GET` | `/api/v1/bookings/{id}` | `client`, `pro`, `support` | None | `StandardResponse[BookingDetailDTO]` | 401, 403, 404 |
| 39 | `POST` | `/api/v1/bookings/{id}/confirm` | Internal Worker, `admin` | `{"payment_settlement_reference": "String"}` | `StandardResponse[BookingDetailDTO]` | 400, 401, 403, 409 |
| 40 | `POST` | `/api/v1/bookings/{id}/accept` | `pro` | None | `StandardResponse[BookingDetailDTO]` | 400, 403, 404, 409 |
| 41 | `POST` | `/api/v1/bookings/{id}/reject` | `pro` | `{"rejection_reason": "String"}` | `StandardResponse[BookingDetailDTO]` | 400, 403, 404 |
| 42 | `POST` | `/api/v1/bookings/{id}/counter-propose` | `pro` | `{"proposed_start_time": "Timestamp", "therapist_note": "..."}` | `StandardResponse[BookingDetailDTO]` | 400, 403, 404, 409 |
| 43 | `POST` | `/api/v1/bookings/{id}/counter/accept` | `client` | None | `StandardResponse[BookingDetailDTO]` | 400, 403, 404, 409 |
| 44 | `POST` | `/api/v1/bookings/{id}/counter/decline`| `client` | None | `StandardResponse[BookingDetailDTO]` | 400, 403, 404 |
| 45 | `POST` | `/api/v1/bookings/{id}/reschedule` | `client`, `pro` | `{"new_start_time": "Timestamp", "reschedule_reason": "..."}` | `StandardResponse[BookingDetailDTO]` | 400 (Cutoff Window), 403, 409 |
| 46 | `POST` | `/api/v1/bookings/{id}/cancel` | `client`, `pro`, `admin` | `{"cancellation_reason": "String (min 10 chars)"}` | `StandardResponse[BookingDetailDTO]` | 400, 403, 404, 422 |
| 47 | `POST` | `/api/v1/bookings/{id}/attendance` | `pro`, `admin` | `{"attendance_status": "attended" / "no_show", "attendance_notes": "..."}` | `StandardResponse[BookingDetailDTO]` | 400, 403, 404 |

### 8.3 BE-WS09: Live Telehealth & Recording (15 Endpoints — EXCLUDED from Batch 1 Implementation)
*Reference catalog entries 48 through 62 (`GET/POST /sessions`, `POST /sessions/{id}/join`, `POST /sessions/{id}/recording/*`, `POST /internal/jibri/webhook`) are catalogued in Wave 1 specifications but strictly excluded from Batch 1 implementation scope.*

---

## 9. Scope Boundaries & Mandatory Exclusions

1. **Under-13 Prohibition:**
   - Registration and access for individuals under age 13 is strictly prohibited.
   - Enforced by birthdate validation during user registration; zero child user records permitted.
2. **Age 13–17 Consent Controls (Zero Guardian Linking):**
   - Minors aged 13–17 maintain autonomous, direct accounts subject to affirmative assent/consent.
   - **Zero Guardian Accounts / Dashboards:** No guardian roles (`guardian`), no parent-child linking models, no guardian proxy login endpoints, and no parental monitoring dashboards. Minor safeguarding is handled strictly through clinical escalation to `safeguarding_cases`.
3. **Zero EHR Functionality & Psychotherapy Process Notes:**
   - No ICD-10 or DSM-5 diagnostic coding entities or fields.
   - No electronic prescriptions (e-prescribing) or pharmacy integration.
   - No medical insurance billing claim engines (EDI 837).
   - Session documentation is strictly limited to non-clinical administrative attendance summaries co-viewable by the client. Private psychotherapy process notes are strictly forbidden.
4. **Jitsi & Jibri Telehealth Exclusion from Batch 1:**
   - Batch 1 scope is strictly confined to BE-WS07 (Engagement, Intake, Consent) and BE-WS08 (Availability, Booking, Scheduling, Rescheduling, Concurrency).
   - Jitsi meeting-room provisioning, WebRTC JWT token generation, headless Jibri recording orchestration, and Cloudflare R2 video storage are **completely excluded from Batch 1 implementation**.
5. **Zero Schema Mutations & No Duplicate ORM Models:**
   - All domain entities map directly onto existing Phase 5 Alembic models in `psychhub_db.models` (`031e6e8c762e_initial_schema.py`). Zero new database migrations or shadow models may be introduced.

---

## 10. Unresolved Decision Register Review (DEC-D-01 through DEC-D-04)

- **DEC-D-01 (Relationship-Creation Trigger Strategy):**
  - Evaluated 4 alternatives: Option A (Intake Review Approval), Option B (Initial Booking Request Approval), Option C (First Completed Session), Option D (Bilateral Service Agreement).
  - **Status:** **DEFERRED** pending Clinical Governance Board & Legal Council sign-off.
  - **Implementation Hook:** `IRelationshipTriggerStrategy` strategy pattern; environment variable `ENGAGEMENT_TRIGGER_STRATEGY`. Enforces blocked relationship creation under APP-01 restriction.
- **DEC-D-02 (Telehealth Recording Retention & Purge Policy):**
  - Evaluated: 30-day auto-purge vs 1-year clinical arc vs 7-year statutory hold vs client on-demand deletion.
  - **Status:** **DEFERRED** to Data Protection Officer (DPO) and KMPDC. Parameterized via `RECORDING_RETENTION_DAYS`, `AUTO_PURGE_ENABLED`.
- **DEC-D-03 (Cancellation Windows & No-Show Penalties):**
  - Evaluated: 24h hard forfeiture vs tiered refund vs therapist waiver.
  - **Status:** **DEFERRED** to Commercial Operations & Group E Financial Architecture. Group D emits domain state events (`cancelled_late`, `no_show`) and delegates fee penalties to Group E. Parameterized via `CANCELLATION_FREE_WINDOW_HOURS`, `RESCHEDULE_WINDOW_HOURS`.
- **DEC-D-04 (Emergency Safeguarding Escalation Protocol):**
  - Evaluated: Clinician autonomous duty vs Platform-assisted supervisor alerting vs Automated dispatch.
  - **Status:** **DEFERRED** to Chief Medical Officer. Recommended baseline: Platform-assisted co-viewing of emergency contacts and blind escalation to `safeguarding_cases`.

---

## 11. Conclusion

The specification extraction and boundary investigation for **PsychHub Phase 6 Batch 1 Group D (Engagement, Booking and Scheduling)** across specialist responsibilities D01 through D07 is complete and verified against all authoritative sources.

The engineering boundaries are well-defined:
1. **D01 Engagement:** Governs the 5-state relationship machine, dynamic intake, and versioned consent, while strictly enforcing the **APP-01 restriction** blocking automated relationship creation.
2. **D02 Booking:** Implements the unified booking pipeline for direct bookings and booking requests, guaranteeing request $\neq$ confirmed appointment.
3. **D03 Availability & Concurrency:** Implements working hours interval algebra and relies unconditionally on the PostgreSQL `ex_slot_reservations_no_overlap` (`btree_gist`) exclusion constraint for double-booking prevention, translating error `23P01` to RFC 7807 HTTP 409 Conflict.
4. **D04 Cancellation & Rescheduling:** Enforces atomic slot swaps, cutoff windows, and no-show attendance marking without hardcoding unapproved financial penalties.
5. **D05 & D06 Integration & Security:** Enforces tripartite lifecycle decoupling (Booking $\neq$ Payment $\neq$ Session) via Transactional Outbox events, default-deny REST APIs, and transaction-local PostgreSQL RLS.
6. **R6 Exclusions:** Minors under 13 blocked; no guardian accounts/dashboards; no EHR/process notes; **Jitsi/Jibri live video and recording completely excluded from Batch 1 implementation**.
7. **D07 QA:** Independent test suites must validate engagement, booking, concurrency, and authorization against a real PostgreSQL instance.

---

## 12. Verification Method

To independently verify the facts, schemas, and specifications documented in this report:

1. **Verify Database Exclusion Constraint & Extensions:**
   - Inspect `database/alembic/versions/031e6e8c762e_initial_schema.py` at lines 1297–1309 to confirm `CREATE EXTENSION IF NOT EXISTS btree_gist;` and `ALTER TABLE slot_reservations ADD CONSTRAINT ex_slot_reservations_no_overlap EXCLUDE USING gist (...)`.
2. **Execute Concurrency Exclusion Test Suite:**
   - Run the dedicated GiST exclusion test suite against a running PostgreSQL test instance:
     ```powershell
     pytest database/tests/concurrency/test_booking_slot_exclusion.py -v
     ```
   - Assert that test `test_overlapping_reservations_rejected` triggers SQLState `23P01` on concurrent overlapping intervals.
3. **Verify Zero Placeholder TODOs in Specifications:**
   - Run regex search across all files in `docs/specifications/wave1_group_d/`:
     ```powershell
     rg -i "\b(TODO|TBD|FIXME|XXX)\b" docs/specifications/wave1_group_d/
     ```
   - Confirm zero unresolved engineering placeholders exist.
4. **Inspect Master API & Authorization Definitions:**
   - View `docs/specifications/wave1_group_d/api_endpoint_catalogue.md` to confirm the 62 endpoint definitions and RFC 7807 error envelopes.
   - View `docs/specifications/wave1_group_d/authorization_and_privacy_matrix.md` to confirm the 4-tier role and RLS policies.
5. **Inspect Unresolved Decision Register:**
   - View `docs/specifications/wave1_group_d/unresolved_decision_register.md` to verify the formal deferral declarations for DEC-D-01, DEC-D-02, DEC-D-03, and DEC-D-04.
