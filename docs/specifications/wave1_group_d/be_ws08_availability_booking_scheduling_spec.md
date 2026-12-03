# BE-WS08: Availability, Booking & Scheduling Detailed Engineering Specification

**Document Identifier:** `PSYCHHUB-P6-WS08-ENG-SPEC-v1.0`  
**Author:** Worker D-M2 (BE-WS08 Specification Engineer)  
**Governing Group:** Group D (Therapist-Client Relationships, Availability, Unified Booking, Live Telehealth & Recording)  
**Central Architectural Authority:** Agent 00 (Backend Lead / Chief Architect)  
**Parent Orchestrator:** `orchestrator_group_d` (`4ddafd6a-97b0-4de7-bef7-8188ec523880`)  
**Target Repository Path:** `docs/specifications/wave1_group_d/be_ws08_availability_booking_scheduling_spec.md`  
**Timestamp:** 2026-11-10T16:00:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification)  
**Wave 1 Compliance:** Specification Only — Strict Phase 5 Schema Adherence, Zero Database Migrations, Zero Placeholder TODOs.

---

## 1. Executive Summary & Architectural Scope

### 1.1 Objective & Purpose
This engineering specification establishes the definitive architecture, mathematical foundations, data models, state machines, and RESTful API contracts for **BE-WS08: Availability, Booking & Scheduling** within the PsychHub mental health and teletherapy platform.

BE-WS08 governs the operational scheduling interface between clients seeking care and licensed mental health practitioners. It manages the temporal availability of professionals, computes collision-free candidate appointment slots, provides a unified booking engine supporting both instant direct bookings and negotiated booking requests, enforces database-level double-booking prevention through PostgreSQL Generalized Search Tree (GiST) exclusion constraints, and orchestrates parameterized rescheduling, cancellations, and no-show tracking.

### 1.2 Core Architectural Capabilities
1. **Dynamic Availability Engine**: Calculates real-time appointment availability by combining weekly recurring working hour profiles, consultation service durations, inter-session buffer intervals, and calendar overrides (vacations, leaves, public holidays). In strict adherence to Phase 5 database modeling, availability is computed at the application service tier and committed dynamically to `slot_reservations`.
2. **Unified Booking Engine**: Unifies instant direct bookings and negotiated booking requests into a single, cohesive booking pipeline utilizing the Phase 5 `bookings` entity, distinguished by `booking_type` (`direct_booking` vs `booking_request`).
3. **Database-Level Double-Booking Prevention**: Employs the native Phase 5 PostgreSQL exclusion constraint `ex_slot_reservations_no_overlap` on table `slot_reservations` using the `btree_gist` extension, enforcing that no two active reservations (`reserved` or `confirmed`) can share overlapping temporal intervals for the same practitioner.
4. **15-Minute Slot Reservation State Machine**: Provides temporary hold semantics on `slot_reservations` with a deterministic 15-minute Time-To-Live (TTL). Expired holds are automatically released by an asynchronous background sweeper and lazy evaluation, liberating the GiST index predicate without requiring row deletion.
5. **Bidirectional Booking Negotiation**: Supports asynchronous appointment negotiations where professionals can accept, decline, or counter-propose alternative consultation times, with client counter-acceptance or decline workflows.
6. **Strict Tripartite Lifecycle Isolation**: Strictly decouples the **Booking Lifecycle** (`bookings.status`), the **Payment Obligation Lifecycle** (`financial_obligations.status`, Group E), and the **Clinical Session Lifecycle** (`sessions.session_status`, BE-WS09). Communication between boundaries occurs exclusively via the PostgreSQL Transactional Outbox pattern (`outbox_events`).
7. **Configurable Policy Hooks**: Defines precise technical mechanisms and event hooks for cancellation windows, rescheduling cutoffs, and no-show attendance recording, avoiding hardcoded or invented financial penalty policies while delegating ledger entries to Group E.

---

## 2. Governing Standards, System Context & Topology

### 2.1 Governing Documents & Phase 5 Baselines
This specification is directly governed by and traces to:
- **Phase 1 Product Definition & Functional Requirements**: Clinical boundaries, consultation workflows, and user roles.
- **Phase 2 Functional Specification**: Marketplace transactions, service catalog, and booking flows.
- **Phase 4 Technical Architecture Specification**: FastAPI modular monolith, transactional outbox, and security baselines.
- **Phase 5 Database Engineering Baseline**: Standalone schema baseline `031e6e8c762e_initial_schema.py` and models in `psychhub_db.models`.
- **Group A Shared Contracts (`wave1_group_a`)**: API response envelopes (`StandardResponse[T]`, `ErrorResponse` RFC 7807), database session management (`get_rls_db`, `transaction_context`), and outbox relay.
- **Group E Financial Contracts (`phase6/group_e`)**: Financial obligations, payment allocation, and `payment.fulfilled` domain events.
- **Group F Operational Contracts (`wave1_group_f`)**: Notification catalogue (`booking_confirmed`, reminders), audit events, and sensitive access logs.

### 2.2 System Topology & Component Interactions

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                CLIENT / THERAPIST FRONTEND                             │
│                  (Next.js Web Application / React Native Mobile App)                   │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │ HTTPS (OpenAPI 3.1 REST API)
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 PSYCHHUB API GATEWAY                                   │
│  - Reverse Proxy (TLS 1.3 Termination, CORS, Rate Limiting)                            │
│  - AuthenticatedPrincipal Dependency Injection (Session Token / JWT)                   │
│  - Transaction-Local RLS Context Propagation (SET LOCAL app.current_user_id)           │
└───────────────────────────────────────────┬────────────────────────────────────────────┘
                                            │
                                            ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          BE-WS08: SCHEDULING & BOOKING DOMAIN                          │
│                                                                                        │
│  ┌──────────────────────────────┐              ┌────────────────────────────────────┐  │
│  │   Availability Calculation   │              │       Unified Booking Engine       │  │
│  │   - Working Hour Templates   │              │   - Direct Booking Pipeline        │  │
│  │   - Buffer Aggregator        │              │   - Booking Request Negotiation    │  │
│  │   - Overrides & Blackouts    │              │   - Rescheduling & Cancellation    │  │
│  │   - Timezone UTC Normalizer  │              │   - Attendance & No-Show Recorder  │  │
│  └──────────────┬───────────────┘              └─────────────────┬──────────────────┘  │
│                 │                                                │                     │
│                 └───────────────────────┬────────────────────────┘                     │
│                                         │                                              │
│                                         ▼                                              │
│                        ┌─────────────────────────────────┐                             │
│                        │     Slot Reservation Engine     │                             │
│                        │  - 15-Minute TTL Hold Enforcer  │                             │
│                        │  - GiST Concurrency Guard       │                             │
│                        │  - Sweeper & Lazy Release Worker│                             │
│                        └────────────────┬────────────────┘                             │
└─────────────────────────────────────────┼──────────────────────────────────────────────┘
                                          │
                                          ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                          POSTGRESQL STORAGE & ISOLATION TIERS                          │
│                                                                                        │
│  [BE-WS08 Core Storage]                                                                │
│  - `slot_reservations` (btree_gist EXCLUDE CONSTRAINT ex_slot_reservations_no_overlap)  │
│  - `bookings` (Unique Reference, Snapshotted Price, Booking Type Discriminator)        │
│                                                                                        │
│  [Group B Identity & Profiles]                 [Group E Financial Settlement]          │
│  - `users`, `user_profiles`                    - `financial_obligations`               │
│  - `professional_profiles`                     - `payments`, `payment_allocations`     │
│  - `professional_services`                     - `finance.ledger_entries`              │
│                                                                                        │
│  [BE-WS09 Live Telehealth]                     [Shared Outbox Pattern]                 │
│  - `sessions` (1:1 with confirmed bookings)    - `outbox_events`                       │
│  - `video_meetings`                            - Poller Relay Worker                   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Domain Entities, Data Models & Phase 5 Schema Mapping

BE-WS08 strictly utilizes the authoritative tables defined in Phase 5 Alembic migration `031e6e8c762e_initial_schema.py` and models in `psychhub_db.models.bookings`, `psychhub_db.models.professionals`, and `psychhub_db.models.identity`. No tables or columns are added or modified during Wave 1.

### 3.1 `slot_reservations` Entity Specification
The `slot_reservations` table (Model: `SlotReservation`) acts as the exclusive physical locking mechanism preventing temporal collisions across professionals.

| Column | Type | Nullable | Default | Description & Invariants |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary key. |
| `professional_profile_id` | `UUID` | No | None | FK $\rightarrow$ `professional_profiles.id` (RESTRICT). Partition key for GiST exclusion. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users.id` (RESTRICT). User holding the slot. |
| `service_id` | `UUID` | No | None | FK $\rightarrow$ `professional_services.id` (RESTRICT). Service being scheduled. |
| `start_time` | `TIMESTAMPTZ` | No | None | Inclusive lower bound of slot interval (UTC). |
| `end_time` | `TIMESTAMPTZ` | No | None | Exclusive upper bound of slot interval (UTC). |
| `status` | `VARCHAR(32)` | No | `'reserved'` | Lifecycle state. Checked: `status IN ('reserved', 'confirmed', 'released', 'expired')`. |
| `expires_at` | `TIMESTAMPTZ` | No | None | Expiration timestamp ($T_{\text{created}} + 15\text{ minutes}$). |
| `created_at` | `TIMESTAMPTZ` | No | `utcnow` | Creation audit timestamp (UTC). |

**Check Constraints:**
- `ck_slot_res_duration`: `end_time > start_time`
- `ck_slot_res_status`: `status IN ('reserved', 'confirmed', 'released', 'expired')`

**PostgreSQL Exclusion Constraint:**
- `ex_slot_reservations_no_overlap`:
  ```sql
  EXCLUDE USING gist (
      professional_profile_id WITH =,
      tstzrange(start_time, end_time) WITH &&
  )
  WHERE (status IN ('reserved', 'confirmed'));
  ```

### 3.2 `bookings` Entity Specification
The `bookings` table (Model: `Booking`) records the commercial and scheduling contract between client and professional.

| Column | Type | Nullable | Default | Description & Invariants |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary key. |
| `booking_reference` | `VARCHAR(32)` | No | None | Human-readable unique identifier (e.g., `BK-20261110-8F92A`). Unique index. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users.id` (RESTRICT). Client account. |
| `professional_profile_id` | `UUID` | No | None | FK $\rightarrow$ `professional_profiles.id` (RESTRICT). Assigned professional. |
| `service_id` | `UUID` | No | None | FK $\rightarrow$ `professional_services.id` (RESTRICT). Service contracted. |
| `slot_reservation_id` | `UUID` | Yes | None | FK $\rightarrow$ `slot_reservations.id` (RESTRICT, Unique). Links to active reservation hold. |
| `start_time` | `TIMESTAMPTZ` | No | None | Scheduled session start timestamp (UTC). |
| `end_time` | `TIMESTAMPTZ` | No | None | Scheduled session end timestamp (UTC). |
| `price_snapshot` | `NUMERIC(12, 2)`| No | None | Immutable price locked at time of booking creation. |
| `currency_snapshot` | `VARCHAR(3)` | No | `'KES'` | ISO 4217 currency code locked at booking creation. |
| `booking_type` | `VARCHAR(32)` | No | `'direct_booking'`| Discriminator: `'direct_booking'` vs `'booking_request'`. |
| `status` | `VARCHAR(32)` | No | `'confirmed'` | Booking state: `'pending_payment'`, `'pending_acceptance'`, `'approved'`, `'counter_proposed'`, `'confirmed'`, `'rescheduled'`, `'cancelled'`, `'completed'`, `'no_show'`. |
| `cancellation_reason` | `TEXT` | Yes | None | Diagnostic note or reason provided if cancelled. |
| `created_at` | `TIMESTAMPTZ` | No | `utcnow` | Creation audit timestamp (UTC). |
| `updated_at` | `TIMESTAMPTZ` | No | `utcnow` | Modification audit timestamp (UTC). |

**Unique Constraints:**
- `uq_bookings_booking_reference`: `booking_reference`
- `uq_bookings_slot_reservation_id`: `slot_reservation_id`

### 3.3 Upstream Entities Consumed (`Group B: Identity & Professionals`)
1. **`professional_profiles`**:
   - `id`: Target for `professional_profile_id`.
   - `user_id`: Links professional profile to `users.id` (needed for video session participant authorization).
   - `consultation_duration_minutes`: Default duration if service does not override.
   - `default_hourly_rate`: Fallback pricing baseline.
   - `currency`: ISO code (default `'KES'`).
   - `is_published`: Direct booking requires `is_published = True`.
2. **`professional_services`**:
   - `id`: Target for `service_id`.
   - `professional_profile_id`: Scopes service to professional.
   - `duration_minutes`: Exact clinical session length (enforces `ck_pro_service_duration: duration_minutes > 0`).
   - `price`: Exact commercial rate (enforces `ck_pro_service_price: price >= 0`).
   - `is_active`: Only active services can be scheduled.

### 3.4 Downstream & Decoupled Entities
1. **`sessions` (Model: `SessionModel`, BE-WS09)**:
   - Holds 1:1 foreign key `booking_id -> bookings.id` (RESTRICT, Unique).
   - Invariant: A `sessions` row is provisioned **only** when `bookings.status` transitions to `'confirmed'`. Booking requests in `pending_acceptance` or direct bookings in `pending_payment` have zero corresponding records in `sessions`.
2. **`financial_obligations` (Group E)**:
   - Polymorphic linkage: `target_type = 'booking'`, `target_id = bookings.id`.
   - Invariant: No foreign key exists in PostgreSQL between `financial_obligations` and `bookings`. All communication occurs via events or application orchestration.

---

## 4. Professional Services, Working Hours, Buffers & Availability Overrides

### 4.1 Application-Layer Availability Modeling
Phase 5 intentionally contains **no physical database tables** for `working_hours`, `availability_rules`, `time_slots`, `buffers`, or `overrides`. Instead, time reservation is handled entirely through dynamic intervals in `slot_reservations`. 

To maintain strict schema compliance without altering migrations, the availability computation engine operates at the application service tier using structured configuration objects, evaluating available candidate intervals dynamically against active `slot_reservations`.

```
┌───────────────────────────────────────────────────────────────────────────────────────┐
│                           APPLICATION AVAILABILITY PIPELINE                           │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Weekly Schedule Template (DayOfWeek, StartLocal, EndLocal, Timezone)              │
│ 2. Apply Calendar Overrides (Holidays, Sick Leave, Custom Hours)                      │
│ 3. Normalize all candidate working blocks to UTC TIMESTAMPTZ                          │
│ 4. Discretize into Service Duration + Buffer Slots                                    │
│ 5. Query PostgreSQL: slot_reservations WHERE professional_id = P                      │
│                      AND status IN ('reserved', 'confirmed')                          │
│                      AND tstzrange(start_time, end_time) && [QueryWindow]             │
│ 6. Interval Subtraction: CandidateSlots \ ExcludedRanges                              │
│ 7. Filter by Minimum Advance Notice (e.g. Now() + 2 hours)                            │
│ 8. Return Available Slots to Client API                                               │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Working Hours Profile Specification
Professionals configure their weekly schedule using an application-level JSON structure stored in professional profile metadata or managed via the availability service:

```json
{
  "professional_profile_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "timezone": "Africa/Nairobi",
  "weekly_schedule": [
    {
      "day_of_week": "monday",
      "time_blocks": [
        { "start_time": "09:00", "end_time": "13:00" },
        { "start_time": "14:00", "end_time": "17:00" }
      ]
    },
    {
      "day_of_week": "tuesday",
      "time_blocks": [
        { "start_time": "09:00", "end_time": "13:00" },
        { "start_time": "14:00", "end_time": "17:00" }
      ]
    },
    {
      "day_of_week": "wednesday",
      "time_blocks": [
        { "start_time": "10:00", "end_time": "16:00" }
      ]
    },
    {
      "day_of_week": "thursday",
      "time_blocks": [
        { "start_time": "09:00", "end_time": "13:00" },
        { "start_time": "14:00", "end_time": "17:00" }
      ]
    },
    {
      "day_of_week": "friday",
      "time_blocks": [
        { "start_time": "09:00", "end_time": "14:00" }
      ]
    }
  ],
  "default_buffer_minutes": 15,
  "min_notice_hours": 2,
  "max_future_days": 30
}
```

### 4.3 Buffer Intervals & Slot Calculation Algebra
To prevent clinician fatigue and accommodate clinical administrative wrap-up:
1. **Consultation Duration ($D_{\text{service}}$)**: The clinical duration defined on `professional_services.duration_minutes` (e.g., 50 minutes).
2. **Post-Session Buffer ($B_{\text{post}}$)**: Rest/admin interval (e.g., 10 minutes).
3. **Total Slot Interval Length**:
   $$\Delta T_{\text{slot}} = D_{\text{service}} + B_{\text{post}}$$
   *Example*: A 50-minute consultation with a 10-minute buffer occupies a 60-minute interval $[T_{\text{start}}, T_{\text{start}} + 60\text{m})$.
4. **Committed Interval**:
   When committed to `slot_reservations`, the `start_time` and `end_time` reflect the **entire blocked interval** ($D_{\text{service}} + B_{\text{post}}$) to guarantee that back-to-back bookings naturally enforce the required buffer.
   - Clinical Session Start: $T_{\text{start}}$
   - Clinical Session End: $T_{\text{session\_end}} = T_{\text{start}} + D_{\text{service}}$
   - Reservation End (Including Buffer): $T_{\text{end}} = T_{\text{session\_end}} + B_{\text{post}}$
   - `bookings.start_time` = $T_{\text{start}}$
   - `bookings.end_time` = $T_{\text{session\_end}}$
   - `slot_reservations.start_time` = $T_{\text{start}}$
   - `slot_reservations.end_time` = $T_{\text{end}}$

### 4.4 Calendar Overrides & Blackout Dates
Calendar overrides supersede the recurring weekly schedule:
- **`blackout`**: Marks a specific date range as unavailable (vacation, medical leave, public holiday, conference).
- **`custom_hours`**: Replaces standard weekly hours for a specific date with bespoke time blocks.

Override Data Contract:
```json
{
  "override_id": "c3a1b8e4-1f2d-4c3e-8a9b-0d1e2f3a4b5c",
  "professional_profile_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "override_type": "blackout",
  "start_date": "2026-12-24",
  "end_date": "2026-12-26",
  "reason": "Christmas Holiday Closure"
}
```

### 4.5 Timezone Normalization Invariants
- **Storage Standard**: All database columns (`start_time`, `end_time`, `expires_at`, `created_at`) store timestamps in UTC (`TIMESTAMPTZ`).
- **Calculation Standard**: The availability engine resolves weekly schedule templates against the professional's declared timezone (`Africa/Nairobi`, UTC+3) taking into account the specific calendar day in that local timezone, and converts the resulting candidate intervals into UTC before evaluating against PostgreSQL.
- **Client Presentation**: APIs accept query parameters in ISO 8601 strings with timezone offset (e.g., `2026-11-15T09:00:00+03:00`) and emit normalized UTC ISO 8601 strings with a `Z` suffix.

---

## 5. Unified Booking Engine Architecture

PsychHub unifies instant direct bookings and negotiated booking requests within a **single cohesive booking system**.

```
                           ┌────────────────────────────┐
                           │   Client Selects Service   │
                           └─────────────┬──────────────┘
                                         │
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
               [Direct Booking Path]           [Booking Request Path]
               (booking_type='direct_booking') (booking_type='booking_request')
                         │                               │
                         ▼                               ▼
             ┌───────────────────────┐       ┌───────────────────────┐
             │ POST /bookings/reserve│       │ POST /bookings/request│
             │ (15-min Hold Created) │       │ (Status: pending_appr)│
             └───────────┬───────────┘       └───────────┬───────────┘
                         │                               │
                         ▼                               ▼
             ┌───────────────────────┐       ┌───────────────────────┐
             │ Status:pending_payment│       │ Professional Reviews  │
             │ Obligation Generated  │       │ (Accept/Reject/Counter│
             └───────────┬───────────┘       └───────────┬───────────┘
                         │                               │
                         │                   ┌───────────┴───────────┐
                         │                   ▼                       ▼
                         │               [Accept]               [Counter]
                         │                   │                       │
                         │                   ▼                       ▼
                         │       ┌───────────────────────┐ ┌───────────────────┐
                         │       │ Status: approved      │ │ Status:           │
                         │       │ (15-min Hold Created) │ │ counter_proposed  │
                         │       └───────────┬───────────┘ └─────────┬─────────┘
                         │                   │                       │
                         │                   │           Client Accepts Counter
                         │                   │                       │
                         │                   ▼                       ▼
                         │       ┌───────────────────────────────────┐
                         └──────►│ Financial Obligation Created      │
                                 │ Client Completes M-Pesa Payment   │
                                 └─────────────────┬─────────────────┘
                                                   │
                                                   ▼
                                 ┌───────────────────────────────────┐
                                 │ CloudEvent: payment.fulfilled     │
                                 │ Booking Status -> confirmed       │
                                 │ Reservation Status -> confirmed   │
                                 │ Provision Session in BE-WS09      │
                                 └───────────────────────────────────┘
```

### 5.1 Direct Booking Workflow
1. **Trigger**: Client selects an available slot for a service supporting direct booking and calls `POST /api/v1/bookings/reserve`.
2. **Slot Reservation Hold**:
   - Inserts `slot_reservations` row with `status = 'reserved'`, `expires_at = NOW() + INTERVAL '15 minutes'`.
   - Guarded by PostgreSQL exclusion constraint `ex_slot_reservations_no_overlap`.
3. **Booking Initialization**:
   - Inserts `bookings` row with `booking_type = 'direct_booking'`, `status = 'pending_payment'`, `slot_reservation_id = slot_reservations.id`.
   - Locks `price_snapshot` and `currency_snapshot` from `professional_services`.
4. **Obligation Creation**:
   - Emits Outbox event `psychhub.clinical.booking.reserved`.
   - Group E creates `financial_obligations` with `target_type = 'booking'`, `target_id = booking.id`, `due_date = expires_at`.
5. **Payment Settlement**:
   - Client pays via M-Pesa STK push.
   - On completion, Group E emits `payment.fulfilled`.
   - BE-WS08 consumes `payment.fulfilled`, transitions `bookings.status = 'confirmed'`, `slot_reservations.status = 'confirmed'`.
   - BE-WS08 invokes BE-WS09 to provision `sessions` row with `session_status = 'scheduled'`.

### 5.2 Booking Request Workflow
1. **Trigger**: Client requests a consultation time for a service requiring therapist approval or outside standard published blocks, calling `POST /api/v1/bookings/request`.
2. **Booking Initialization**:
   - Inserts `bookings` row with `booking_type = 'booking_request'`, `status = 'pending_acceptance'`, `slot_reservation_id = NULL`.
   - Price and currency are snapshotted.
   - No row is inserted into `slot_reservations` yet, ensuring the therapist's calendar is not blocked prior to therapist review.
3. **Notification**:
   - Outbox event `psychhub.clinical.booking.requested` emitted. Group F notifies professional via email/in-app alert.
4. **Review Window**:
   - Request has a configurable expiration deadline (e.g., 24 hours, or $T_{\text{start}} - 2\text{ hours}$).

---

## 6. Booking Negotiation Protocol & Time Proposals

When a booking request (`booking_type = 'booking_request'`) is pending review (`status = 'pending_acceptance'`), the assigned professional can execute one of three actions:

### 6.1 Action A: Professional Acceptance
- **Endpoint**: `POST /api/v1/bookings/{booking_id}/accept`
- **Execution Logic**:
  1. Verifies caller is assigned professional (`professional_profiles.user_id == current_user_id`).
  2. Asserts current status is `pending_acceptance`.
  3. Attempts to insert `slot_reservations` row for the requested $[start\_time, end\_time + buffer)$ with `status = 'reserved'`, `expires_at = NOW() + INTERVAL '15 minutes'`.
  4. If exclusion constraint raises `23P01`, returns HTTP 409 Conflict (therapist has another commitment).
  5. Updates `bookings`: `status = 'approved'`, `slot_reservation_id = slot_reservations.id`.
  6. Emits Outbox event `psychhub.clinical.booking.approved`.
  7. Group E generates `financial_obligations` row with 15-minute payment window. Client is notified to complete payment.

### 6.2 Action B: Professional Rejection
- **Endpoint**: `POST /api/v1/bookings/{booking_id}/reject`
- **Payload**: `{ "rejection_reason": "Clinically unsuitable / Out of practice scope" }`
- **Execution Logic**:
  1. Verifies caller is assigned professional.
  2. Updates `bookings`: `status = 'rejected'`, `cancellation_reason = rejection_reason`.
  3. If any temporary reservation existed, updates `slot_reservations.status = 'released'`.
  4. Emits Outbox event `psychhub.clinical.booking.rejected`. Group F notifies client.

### 6.3 Action C: Professional Counter-Proposal (Alternative Time Proposal)
- **Endpoint**: `POST /api/v1/bookings/{booking_id}/counter-propose`
- **Payload**:
  ```json
  {
    "proposed_start_time": "2026-11-16T14:00:00Z",
    "proposed_end_time": "2026-11-16T14:50:00Z",
    "therapist_note": "I am in clinical supervision during your requested time, but free at 2:00 PM."
  }
  ```
- **Execution Logic**:
  1. Validates proposed times against professional's own schedule and service duration.
  2. Updates `bookings`:
     - `status = 'counter_proposed'`
     - `start_time = proposed_start_time`
     - `end_time = proposed_end_time`
     - `cancellation_reason = therapist_note`
  3. Emits Outbox event `psychhub.clinical.booking.counter_proposed`.
  4. Group F dispatches notification to client with proposed times and note.

### 6.4 Client Review of Counter-Proposal
The client evaluates the counter-proposal:
1. **Client Accepts Counter**:
   - Endpoint: `POST /api/v1/bookings/{booking_id}/counter/accept`
   - Atomically attempts to reserve the counter-proposed slot in `slot_reservations` (`status = 'reserved'`, `expires_at = NOW() + 15m`).
   - If GiST conflict occurs (slot was taken in interim), returns 409 Conflict.
   - Updates `bookings`: `status = 'approved'`, `slot_reservation_id = slot_reservations.id`.
   - Triggers Group E payment obligation generation.
2. **Client Declines Counter**:
   - Endpoint: `POST /api/v1/bookings/{booking_id}/counter/decline`
   - Updates `bookings`: `status = 'rejected'`, `cancellation_reason = 'Client declined alternative proposal'`.
   - Releases any reservation holds.

---

## 7. Concurrency Architecture & PostgreSQL GiST Exclusion Constraint

### 7.1 Constraint Architecture & Mechanics
Concurrency double-booking prevention is enforced natively at the database engine layer via Alembic migration `031e6e8c762e_initial_schema.py`:

```sql
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

#### Detailed Element Breakdown:
1. **Generalized Search Tree (`gist`)**: Enables multi-dimensional bounding box indexing over temporal intervals.
2. **B-Tree Extension (`btree_gist`)**: Extends GiST to support standard scalar equality operators (`=`) on `UUID` columns (`professional_profile_id`). This partitions the index so each therapist's calendar operates as an isolated namespace.
3. **Temporal Range Algebra (`tstzrange`)**: Constructs a timestamp with time zone range. The overlap operator `&&` returns `TRUE` if:
   $$\max(\text{start}_1, \text{start}_2) < \min(\text{end}_1, \text{end}_2)$$
4. **Half-Open Intervals $[start, end)$**:
   PostgreSQL `tstzrange` defaults to canonical half-open bounds: inclusive start, exclusive end.
   - Slot A: `[10:00, 11:00)`
   - Slot B: `[11:00, 12:00)`
   - Evaluation: $\max(10:00, 11:00) < \min(11:00, 12:00) \implies 11:00 < 11:00 \implies \mathbf{FALSE}$.
   - **Result**: Adjacent back-to-back appointments share exact boundary points without collision!
5. **Partial Index Predicate (`WHERE (status IN ('reserved', 'confirmed'))`)**:
   Only active reservation holds and confirmed bookings are indexed. When a reservation transitions to `released` or `expired`, PostgreSQL immediately ceases to evaluate it in the partial index. The identical time interval can be reserved by another client immediately without executing `DELETE` statements.

### 7.2 Database Exception Translation Workflow
When two concurrent transactions attempt to insert or update overlapping slots for the same professional:

```
[Transaction 1: Client A]            [Transaction 2: Client B]             [PostgreSQL Engine]
           │                                    │                                    │
    INSERT slot_reservations                    │                                    │
    [10:00, 11:00) status=reserved              │                                    │
           │                                    │                                    │
           ├────────────────────────────────────┼───────────────────────────────────►│ Index checks GiST: Clear
           │                                    │                                    │ Written to WAL / Locked
           │                             INSERT slot_reservations                    │
           │                             [10:30, 11:30) status=reserved              │
           │                                    │                                    │
           │                                    ├───────────────────────────────────►│ Index checks GiST:
           │                                    │                                    │ COLLISION DETECTED!
           │                                    │◄───────────────────────────────────┤ ERROR 23P01
           │                                    │                                    │ exclusion_violation
           │                                    ▼                                    │
           │                           SQLAlchemy catches:                           │
           │                           IntegrityError(23P01)                         │
           │                                    │                                    │
    COMMIT │                                    ▼                                    │
           ├────────────────────────────────────────────────────────────────────────►│ Committed
    201 Created                                 │                                    │
                                                ▼                                    │
                                       Map to Application:                           │
                                       SlotUnavailableConflictException              │
                                                │                                    │
                                                ▼                                    │
                                       HTTP 409 Conflict                             │
                                       RFC 7807 Error Response                       │
                                       Suggest 3 Adjacent Slots                      │
```

#### Error Translation Mapping:
1. PostgreSQL Engine: Raises SQLState `23P01` (`exclusion_violation`) with constraint name `ex_slot_reservations_no_overlap`.
2. SQLAlchemy Driver: Intercepts `psycopg.errors.ExclusionViolation`, raising `sqlalchemy.exc.IntegrityError`.
3. Repository / Service Layer:
   ```python
   try:
       session.flush()
   except IntegrityError as exc:
       session.rollback()
       if "ex_slot_reservations_no_overlap" in str(exc) or "23P01" in str(exc):
           raise SlotUnavailableConflictException(
               professional_profile_id=pro_id,
               requested_start=start_time,
               requested_end=end_time
           ) from exc
       raise
   ```
4. FastAPI Global Exception Handler: Formats an RFC 7807 response with HTTP status `409 Conflict`:
   ```json
   {
     "type": "https://api.psychhub.co.ke/v1/errors/slot-already-reserved",
     "title": "Slot Unavailable Conflict",
     "status": 409,
     "detail": "The requested consultation slot is no longer available. Another client has reserved or confirmed this interval.",
     "instance": "/api/v1/bookings/reserve",
     "error_code": "SLOT_ALREADY_RESERVED",
     "suggested_slots": [
       { "start_time": "2026-11-15T11:15:00Z", "end_time": "2026-11-15T12:05:00Z" },
       { "start_time": "2026-11-15T13:00:00Z", "end_time": "2026-11-15T13:50:00Z" },
       { "start_time": "2026-11-15T14:00:00Z", "end_time": "2026-11-15T14:50:00Z" }
     ]
   }
   ```

---

## 8. Slot Reservation Engine & 15-Minute Expiration Lifecycle

### 8.1 Reservation State Machine
The `SlotReservation` entity transitions through four distinct states:

```mermaid
stateDiagram-v2
    [*] --> reserved: Hold Created (expires_at = NOW + 15m)
    reserved --> confirmed: payment.fulfilled Received
    reserved --> released: User Cancels Checkout / Navigates Away
    reserved --> expired: 15-Minute TTL Elapses Without Payment
    confirmed --> released: Booking Rescheduled or Cancelled
```

| State | GiST Index Active? | Description |
| :--- | :--- | :--- |
| `reserved` | **YES** | Temporary hold. Blocks competing clients from reserving this window. |
| `confirmed` | **YES** | Permanent booking confirmed. Guarantees schedule commitment. |
| `released` | **NO** | Released prior to or following booking mutation. Window immediately free. |
| `expired` | **NO** | TTL elapsed without payment. Window immediately free. |

### 8.2 Dual-Tier Expiration Release Strategy
To guarantee that stale holds do not permanently lock therapist calendars, BE-WS08 implements a **dual-tier expiration architecture**:

#### Tier 1: Asynchronous Background Sweeper Job (ARQ / Redis Worker)
- **Schedule**: Executes every 60 seconds.
- **Query Pattern**:
  ```sql
  UPDATE slot_reservations
  SET status = 'expired'
  WHERE id IN (
      SELECT id
      FROM slot_reservations
      WHERE status = 'reserved'
        AND expires_at < NOW()
      ORDER BY expires_at ASC
      LIMIT 100
      FOR UPDATE SKIP LOCKED
  );
  ```
- **Concurrency Safe**: `FOR UPDATE SKIP LOCKED` guarantees multiple worker nodes do not contend on the same expired rows.
- **Side Effect**: Emits Outbox event `psychhub.clinical.reservation.expired`. If a linked `bookings` row exists in `pending_payment`, it transitions to `cancelled`.

#### Tier 2: Lazy Evaluation on Availability Queries
- When a client queries available slots for a professional via `GET /api/v1/availability/professionals/{id}/slots`, the query automatically filters out reservations where `status = 'reserved' AND expires_at < NOW()`.
- If an incoming reservation request targets an un-swept row that has passed its `expires_at`, the reservation service atomically transitions that specific row to `'expired'` before attempting insertion, preventing false-positive 409 conflicts.

### 8.3 Late Payment Race Condition Handling
In mobile money systems (such as Safaricom M-Pesa), network latency or delayed user PIN entry can result in payment confirmation arriving **after** the 15-minute hold has expired:
1. **Scenario**: Hold expires at $T + 15\text{m}$. Sweeper marks slot `expired`. At $T + 16\text{m}$, M-Pesa webhook arrives (`payment.fulfilled`).
2. **Resolution Protocol**:
   - Check if slot interval was reserved by a subsequent client.
   - **Case A (Slot Still Free)**: Re-acquire slot reservation immediately (`status = 'confirmed'`), confirm booking, provision session.
   - **Case B (Slot Taken by Another Client)**: Do **NOT** double-book. Mark payment as `unallocated_payment` in Group E. Emit event `psychhub.clinical.booking.expired_payment_conflict`. Group E routes payment to client wallet credit or initiates an automated M-Pesa B2C refund. Client is notified to select another time slot.

---

## 9. Rescheduling Protocols, Cancellation Windows & No-Show Handling

In strict adherence to project restrictions against inventing arbitrary business policies, BE-WS08 defines the **technical mechanisms, audit trails, and configuration hooks** while leaving specific hours, percentages, and fees as parameterized system settings.

### 9.1 Rescheduling Protocol
Rescheduling moves a confirmed booking to a new time slot. To prevent data corruption or orphaned slots, rescheduling executes as an **atomic transaction**:

```
[Client Requests Reschedule]
            │
            ▼
┌────────────────────────────────────────────────────────┐
│ 1. Validate Cutoff Window                              │
│    Assert: NOW() <= booking.start_time - CutoffHours   │
│    (Default Cutoff: 24 Hours)                          │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│ 2. Create New SlotReservation                          │
│    Insert into slot_reservations for target time       │
│    GiST Constraint verifies zero overlap               │
└───────────────────────────┬────────────────────────────┘
                            │
            ┌───────────────┴───────────────┐
            ▼                               ▼
       [Conflict 23P01]                 [Success]
            │                               │
            ▼                               ▼
   Rollback Transaction           ┌────────────────────────────────────┐
   HTTP 409 Conflict              │ 3. Update Original SlotReservation │
   Original Booking Unchanged     │    Set status = 'released'         │
                                  └─────────────────┬──────────────────┘
                                                    │
                                                    ▼
                                  ┌────────────────────────────────────┐
                                  │ 4. Mutate Booking Entity           │
                                  │    start_time = new_start          │
                                  │    end_time = new_end              │
                                  │    slot_reservation_id = new_res.id│
                                  │    status = 'confirmed' (or 'resch')│
                                  └─────────────────┬──────────────────┘
                                                    │
                                                    ▼
                                  ┌────────────────────────────────────┐
                                  │ 5. Reschedule BE-WS09 Session      │
                                  │    Update sessions scheduled time  │
                                  │    Emit: booking.rescheduled       │
                                  └────────────────────────────────────┘
```

### 9.2 Cancellation Windows & Policy Hooks
Cancellations can be initiated by either the Client or the Professional:
- **Endpoint**: `POST /api/v1/bookings/{booking_id}/cancel`
- **Cancellation Cutoff Hook (`cancellation_cutoff_hours`)**: Configurable threshold (e.g., 24 hours prior to `start_time`).
- **Audit & Reason Capture**: Requires mandatory `cancellation_reason` (minimum 10 characters).

#### Transition Execution:
1. `bookings.status` transitions to `'cancelled'`.
2. `bookings.cancellation_reason` persists the reason.
3. Linked `slot_reservations.status` transitions to `'released'`.
4. Downstream `sessions.session_status` (if existing) transitions to `'cancelled'`.
5. Emits Outbox event `psychhub.clinical.booking.cancelled` containing:
   - `booking_id`, `cancelled_by_user_id`, `cancelled_by_role`
   - `hours_before_session`: Temporal difference in hours.
   - `refund_eligibility`: Evaluation flag (`full_refund`, `partial_refund`, `no_refund`) passed to Group E based on active policy hooks. Group E executes all ledger entries.

### 9.3 Post-Session Attendance & No-Show Handling Hooks
Following the scheduled consultation time, the platform or therapist records attendance:
- **Endpoint**: `POST /api/v1/bookings/{booking_id}/attendance`
- **Permitted Attendance Statuses**:
  - `attended`: Both participants joined and conducted consultation.
  - `client_no_show`: Professional was present in waiting room/meeting; client failed to connect within grace period (e.g., 15 minutes).
  - `professional_no_show`: Client was present; professional failed to connect.
  - `mutual_no_show`: Neither party joined.

#### Invariants & Processing:
1. Updates `bookings.status` to `'completed'` or `'no_show'`.
2. Updates `sessions.session_status` to `'completed'` or `'no_show'`.
3. Emits Outbox event `psychhub.clinical.booking.attendance_recorded`.
4. **Financial Separation**: Group D does **NOT** debit client balances, credit professional earnings, or impose penalty fees directly. Group E consumes `attendance_recorded` and executes appropriate financial settlements in accordance with commercial governance rules.

---

## 10. Tripartite Lifecycle Decoupling & Cross-Group Integration

### 10.1 Strict Tripartite Lifecycle Isolation Invariant
To eliminate distributed race conditions, deadlocks, and cross-domain coupling, PsychHub enforces strict isolation across three independent state machines:

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                 TRIPARTITE LIFECYCLE DECOUPLING                                 │
├───────────────────────────────┬───────────────────────────────┬─────────────────────────────────┤
│ 1. BOOKING LIFECYCLE          │ 2. PAYMENT LIFECYCLE (GROUP E)│ 3. SESSION LIFECYCLE (BE-WS09)  │
│ (Entity: `bookings`)          │ (Entity: `financial_obligations│ (Entity: `sessions`)           │
├───────────────────────────────┼───────────────────────────────┼─────────────────────────────────┤
│ - `pending_payment`           │ - `pending`                   │ (No session record exists)      │
│ - `pending_acceptance`        │ (No obligation exists yet)    │ (No session record exists)      │
│ - `approved`                  │ - `pending`                   │ (No session record exists)      │
│ - `counter_proposed`          │ (No obligation exists yet)    │ (No session record exists)      │
│ - `confirmed`                 │ - `paid`                      │ - `scheduled`                   │
│ - `rescheduled`               │ - `paid`                      │ - `scheduled` (updated times)   │
│ - `cancelled`                 │ - `cancelled` or `refunded`   │ - `cancelled`                   │
│ - `completed`                 │ - `paid` (settled)            │ - `completed`                   │
│ - `no_show`                   │ - `paid` (disposition by GE)  │ - `no_show`                     │
└───────────────────────────────┴───────────────────────────────┴─────────────────────────────────┘
```

#### Core Invariants:
1. **No Embedded States**: `bookings` does not contain a `payment_status` column. `financial_obligations` does not contain a `booking_status` column.
2. **Zero Inlined Sessions**: An unconfirmed booking request or unpaid reservation has **no** corresponding row in `sessions`.
3. **Asynchronous Handshake**: All state propagation is driven by domain events relayed through `outbox_events`.

### 10.2 Outbox Domain Events Emitted by BE-WS08

#### 1. `psychhub.clinical.booking.reserved`
Emitted when a 15-minute slot reservation is secured.
```json
{
  "event_id": "a1b2c3d4-e5f6-4a5b-8c9d-0e1f2a3b4c5d",
  "event_type": "psychhub.clinical.booking.reserved",
  "occurred_at": "2026-11-10T16:05:00Z",
  "producer_module": "bookings",
  "data": {
    "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "booking_reference": "BK-20261110-8F92A",
    "client_user_id": "u-4a2e-9c76-5d7d965e3b52",
    "professional_profile_id": "p-8b3f-1c45-9e6a718b2c44",
    "service_id": "s-7c2a-4b91-8d3e659c1a00",
    "start_time": "2026-11-15T10:00:00Z",
    "end_time": "2026-11-15T10:50:00Z",
    "price_snapshot": 3500.00,
    "currency_snapshot": "KES",
    "reservation_expires_at": "2026-11-10T16:20:00Z"
  }
}
```

#### 2. `psychhub.clinical.booking.confirmed`
Emitted when payment settles and the appointment is officially confirmed.
```json
{
  "event_id": "b2c3d4e5-f6a7-4b5c-9d0e-1f2a3b4c5d6e",
  "event_type": "psychhub.clinical.booking.confirmed",
  "occurred_at": "2026-11-10T16:12:30Z",
  "producer_module": "bookings",
  "data": {
    "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "booking_reference": "BK-20261110-8F92A",
    "client_user_id": "u-4a2e-9c76-5d7d965e3b52",
    "professional_profile_id": "p-8b3f-1c45-9e6a718b2c44",
    "start_time": "2026-11-15T10:00:00Z",
    "end_time": "2026-11-15T10:50:00Z",
    "service_title": "Individual Psychotherapy Session"
  }
}
```

#### 3. `psychhub.clinical.booking.cancelled`
Emitted when a booking is cancelled.
```json
{
  "event_id": "c3d4e5f6-a7b8-4c5d-0e1f-2a3b4c5d6e7f",
  "event_type": "psychhub.clinical.booking.cancelled",
  "occurred_at": "2026-11-12T09:00:00Z",
  "producer_module": "bookings",
  "data": {
    "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "booking_reference": "BK-20261110-8F92A",
    "cancelled_by_user_id": "u-4a2e-9c76-5d7d965e3b52",
    "cancelled_by_role": "client",
    "cancellation_reason": "Family emergency travel",
    "hours_before_session": 73.0,
    "refund_eligibility": "full_refund"
  }
}
```

### 10.3 Inbound Domain Events Consumed by BE-WS08

#### 1. `payment.fulfilled` (Produced by Group E)
- **Routing Filter**: `obligation_type == 'booking_session'` AND `target_type == 'booking'`.
- **Payload**:
  ```json
  {
    "payment_id": "pay-5d6e7f-8a9b-4c0d-1e2f",
    "obligation_id": "ob-1a2b3c-4d5e-6f7a-8b9c",
    "target_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "amount_settled": 3500.00,
    "currency": "KES",
    "settled_at": "2026-11-10T16:12:00Z"
  }
  ```
- **Handler Actions**:
  1. Fetch `bookings` row by `target_id`.
  2. Verify booking is in `pending_payment` or `approved`.
  3. Update `bookings.status = 'confirmed'`.
  4. Update linked `slot_reservations.status = 'confirmed'`.
  5. Provision `sessions` record via BE-WS09 client interface (`provision_clinical_session`).
  6. Emit `psychhub.clinical.booking.confirmed`.

---

## 11. Comprehensive REST API Endpoint Catalogue

All endpoints conform to Group A API conventions: strict Pydantic v2 schemas, `StandardResponse[T]` / `PaginatedResponse[T]` envelopes, and RFC 7807 error envelopes.

### 11.1 Endpoint Overview Matrix

| HTTP Method | Route Path | Primary Actor | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/availability/professionals/{id}/slots` | Public / Client | Query available appointment slots for a practitioner over a date range. |
| `POST` | `/api/v1/bookings/reserve` | Client | Create a 15-minute temporary hold on a slot (Direct Booking step 1). |
| `POST` | `/api/v1/bookings/request` | Client | Submit an asynchronous booking request requiring therapist review. |
| `POST` | `/api/v1/bookings/{id}/accept` | Professional | Professional accepts a pending booking request; establishes 15m hold. |
| `POST` | `/api/v1/bookings/{id}/reject` | Professional | Professional declines a pending booking request with reason. |
| `POST` | `/api/v1/bookings/{id}/counter-propose`| Professional | Professional proposes alternative consultation times. |
| `POST` | `/api/v1/bookings/{id}/counter/accept` | Client | Client accepts counter-proposed times; secures 15m hold. |
| `POST` | `/api/v1/bookings/{id}/counter/decline`| Client | Client declines counter-proposal; terminates request. |
| `POST` | `/api/v1/bookings/{id}/reschedule` | Client / Pro | Atomically moves confirmed booking to a new available slot. |
| `POST` | `/api/v1/bookings/{id}/cancel` | Client / Pro | Cancels booking, releases slot, evaluates cancellation window. |
| `POST` | `/api/v1/bookings/{id}/attendance` | Professional / Admin| Records post-session attendance (`attended`, `no_show`). |
| `GET` | `/api/v1/bookings/{id}` | Client / Pro | Retrieves full booking detail, reference, and current status. |
| `GET` | `/api/v1/bookings` | Authenticated | Lists user bookings with status filters and cursor pagination. |

---

### 11.2 Endpoint Specifications

#### 1. Query Availability Slots
- **`GET /api/v1/availability/professionals/{professional_profile_id}/slots`**
- **Query Parameters**:
  - `service_id`: `UUID` (Mandatory: determines duration and buffer)
  - `start_date`: `YYYY-MM-DD` (Mandatory, max 30 days in future)
  - `end_date`: `YYYY-MM-DD` (Mandatory, max 14-day window per query)
- **Response `200 OK`**:
  ```json
  {
    "meta": {
      "correlation_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "timestamp": "2026-11-10T16:15:00Z",
      "status_code": 200
    },
    "data": {
      "professional_profile_id": "p-8b3f-1c45-9e6a718b2c44",
      "service_id": "s-7c2a-4b91-8d3e659c1a00",
      "duration_minutes": 50,
      "buffer_minutes": 10,
      "timezone": "Africa/Nairobi",
      "available_slots": [
        {
          "start_time": "2026-11-15T07:00:00Z",
          "end_time": "2026-11-15T07:50:00Z",
          "local_display_start": "2026-11-15T10:00:00+03:00",
          "local_display_end": "2026-11-15T10:50:00+03:00"
        },
        {
          "start_time": "2026-11-15T08:00:00Z",
          "end_time": "2026-11-15T08:50:00Z",
          "local_display_start": "2026-11-15T11:00:00+03:00",
          "local_display_end": "2026-11-15T11:50:00+03:00"
        }
      ]
    }
  }
  ```

#### 2. Create Slot Reservation (Direct Booking Step 1)
- **`POST /api/v1/bookings/reserve`**
- **Authorization**: Role `client`.
- **Request Body**:
  ```json
  {
    "professional_profile_id": "p-8b3f-1c45-9e6a718b2c44",
    "service_id": "s-7c2a-4b91-8d3e659c1a00",
    "start_time": "2026-11-15T07:00:00Z",
    "idempotency_key": "idem-res-12345"
  }
  ```
- **Response `201 Created`**:
  ```json
  {
    "meta": {
      "correlation_id": "c1d2e3f4-a5b6-7c8d-9e0f-1a2b3c4d5e6f",
      "timestamp": "2026-11-10T16:16:00Z",
      "status_code": 201
    },
    "data": {
      "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "booking_reference": "BK-20261110-8F92A",
      "slot_reservation_id": "res-4a5b-6c7d-8e9f",
      "booking_type": "direct_booking",
      "status": "pending_payment",
      "start_time": "2026-11-15T07:00:00Z",
      "end_time": "2026-11-15T07:50:00Z",
      "price_snapshot": 3500.00,
      "currency_snapshot": "KES",
      "hold_expires_at": "2026-11-10T16:31:00Z",
      "seconds_remaining": 900
    }
  }
  ```
- **Error `409 Conflict` (PostgreSQL `23P01` GiST Collision)**:
  ```json
  {
    "type": "https://api.psychhub.co.ke/v1/errors/slot-already-reserved",
    "title": "Slot Unavailable Conflict",
    "status": 409,
    "detail": "The requested appointment interval is already reserved by another user.",
    "instance": "/api/v1/bookings/reserve",
    "error_code": "SLOT_ALREADY_RESERVED"
  }
  ```

#### 3. Submit Booking Request
- **`POST /api/v1/bookings/request`**
- **Authorization**: Role `client`.
- **Request Body**:
  ```json
  {
    "professional_profile_id": "p-8b3f-1c45-9e6a718b2c44",
    "service_id": "s-7c2a-4b91-8d3e659c1a00",
    "start_time": "2026-11-16T11:00:00Z",
    "client_notes": "Seeking assistance with acute workplace anxiety."
  }
  ```
- **Response `201 Created`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 201 },
    "data": {
      "booking_id": "bk-request-5a6b7c",
      "booking_reference": "BK-20261110-REQ01",
      "booking_type": "booking_request",
      "status": "pending_acceptance",
      "start_time": "2026-11-16T11:00:00Z",
      "end_time": "2026-11-16T11:50:00Z",
      "price_snapshot": 3500.00,
      "currency_snapshot": "KES",
      "created_at": "2026-11-10T16:20:00Z"
    }
  }
  ```

#### 4. Professional Accepts Request
- **`POST /api/v1/bookings/{booking_id}/accept`**
- **Authorization**: Role `professional` (Owner of profile).
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "booking_id": "bk-request-5a6b7c",
      "status": "approved",
      "slot_reservation_id": "res-new-hold-789",
      "hold_expires_at": "2026-11-10T16:35:00Z",
      "message": "Booking request accepted. 15-minute client payment window initiated."
    }
  }
  ```

#### 5. Professional Counter-Proposes Alternative Time
- **`POST /api/v1/bookings/{booking_id}/counter-propose`**
- **Authorization**: Role `professional`.
- **Request Body**:
  ```json
  {
    "proposed_start_time": "2026-11-16T14:00:00Z",
    "therapist_note": "I have clinical supervision during the morning, but am available at 2:00 PM."
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "booking_id": "bk-request-5a6b7c",
      "status": "counter_proposed",
      "start_time": "2026-11-16T14:00:00Z",
      "end_time": "2026-11-16T14:50:00Z",
      "therapist_note": "I have clinical supervision during the morning, but am available at 2:00 PM."
    }
  }
  ```

#### 6. Reschedule Confirmed Booking
- **`POST /api/v1/bookings/{booking_id}/reschedule`**
- **Authorization**: Role `client` or `professional` (Participant).
- **Request Body**:
  ```json
  {
    "new_start_time": "2026-11-18T09:00:00Z",
    "reschedule_reason": "Rescheduling due to medical appointment conflict"
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "booking_reference": "BK-20261110-8F92A",
      "status": "confirmed",
      "previous_start_time": "2026-11-15T07:00:00Z",
      "new_start_time": "2026-11-18T09:00:00Z",
      "new_end_time": "2026-11-18T09:50:00Z",
      "slot_reservation_id": "res-new-reschedule-id"
    }
  }
  ```
- **Error `400 Bad Request` (Cutoff Window Violation)**:
  ```json
  {
    "type": "https://api.psychhub.co.ke/v1/errors/reschedule-cutoff-violation",
    "title": "Reschedule Cutoff Window Exceeded",
    "status": 400,
    "detail": "Appointments cannot be rescheduled less than 24 hours prior to commencement.",
    "error_code": "RESCHEDULE_WINDOW_CLOSED"
  }
  ```

#### 7. Cancel Booking
- **`POST /api/v1/bookings/{booking_id}/cancel`**
- **Authorization**: Participant or Admin.
- **Request Body**:
  ```json
  {
    "cancellation_reason": "Client unwell and unable to attend session"
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "status": "cancelled",
      "refund_eligibility": "full_refund",
      "slot_released": true
    }
  }
  ```

#### 8. Record Post-Session Attendance
- **`POST /api/v1/bookings/{booking_id}/attendance`**
- **Authorization**: Role `professional` (Assigned) or `admin`.
- **Request Body**:
  ```json
  {
    "attendance_status": "attended",
    "attendance_notes": "Session conducted successfully."
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "booking_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
      "booking_status": "completed",
      "attendance_status": "attended"
    }
  }
  ```

---

## 12. Security, Authorization & Privacy Controls

### 12.1 Authentication & Principal Scoping
All booking and availability mutations enforce role-based and relationship-scoped authorization:
- `require_active_principal()`: Rejects unauthenticated, suspended, or deactivated accounts (`401 Unauthorized` / `403 Forbidden`).
- **Client Route Guards**: Asserts `current_user_id == bookings.client_user_id`.
- **Professional Route Guards**: Asserts `current_user_id == professional_profiles.user_id` where `professional_profiles.id == bookings.professional_profile_id`.
- **Cross-Client Snooping Protection**: Querying availability endpoints returns temporal intervals **without** disclosing the identity, user ID, or clinical nature of any existing conflicting bookings.

### 12.2 Row-Level Security (RLS) Context
Database transactions execute within the standard Group A RLS wrapper:
```sql
SELECT set_config('app.current_user_id', :user_id, true),
       set_config('app.current_role', :role, true);
```
Even if application routing logic were compromised, PostgreSQL RLS policies prevent unauthorized inspection of clinical tables.

### 12.3 Audit Logging & Immutability
- **Standard Audit Trail**: All booking creation, negotiation, rescheduling, and cancellation events are logged to `audit_events` in the same transaction.
- **Trigger Immutability**: Prohibits SQL `UPDATE` and `DELETE` on `audit_events`.
- **Zero Process Notes**: Booking records, cancellation reasons, and attendance logs are strictly administrative. Clinical symptoms, diagnoses, or intimate psychotherapeutic notes are **strictly prohibited** from booking records.

---

## 13. Edge Cases, Failure Modes & Resilience

| Edge Case / Failure Mode | Root Cause / Trigger | Technical Resolution Protocol |
| :--- | :--- | :--- |
| **Simultaneous Hold Race** | Two clients click "Book" on identical slot at same millisecond | PostgreSQL GiST exclusion raises `23P01` on 2nd transaction. 2nd client receives RFC 7807 409 Conflict with 3 suggested adjacent slots. |
| **STK Push Latency Past 15m** | Safaricom callback delayed by 18 minutes; sweeper marked hold `expired` | Inbound handler checks if interval remains unreserved. If free, re-confirms reservation. If taken, marks payment `unallocated_payment` in Group E for automated B2C refund. |
| **Partial / Fragmented Hold** | Client reserves slot $S_1$; professional updates recurring hours to end earlier | Existing reservations are honored. Availability engine only restricts **future** candidate slot generation. |
| **Therapist Blackout Override Collision** | Therapist places blackout over date with already confirmed bookings | System flags conflict: blocks blackout creation until confirmed appointments are explicitly rescheduled or refunded with patient consent. |
| **Client Disconnects Mid-Checkout** | Client closes browser after slot reservation hold is created | 15-minute TTL elapses; background sweeper automatically transitions `slot_reservations.status = 'expired'`, liberating slot for other clients. |
| **Idempotency Replay on Reserve** | Client double-taps "Confirm" button sending duplicate requests | Client provides `idempotency_key`. Deduplication filter checks cache / unique reference and returns existing reservation payload without second GiST insert. |
| **Database Pool Checkin Leakage** | Worker returns connection to pool after setting transaction context | Engine event listener executes `RESET ALL` and clears `app.current_user_id`, eliminating cross-tenant contamination. |

---

## 14. Acceptance Criteria & Compliance Matrix

| # | Requirement | Implementation & Architectural Evidence | Compliance Status |
| :--- | :--- | :--- | :--- |
| **AC-01** | Dynamic Working Hours & Buffers | Application-tier calculation algebra combining weekly templates, service duration, and post-session buffers. | **MET** |
| **AC-02** | Calendar Overrides & Blackouts | Blackout ranges and custom hour overrides subtract from candidate working blocks before reservation evaluation. | **MET** |
| **AC-03** | Unified Booking Engine | Cohesive architecture supporting direct bookings and requests via `bookings.booking_type`. | **MET** |
| **AC-04** | PostgreSQL GiST Exclusion Constraint | Explicitly models `ex_slot_reservations_no_overlap` on `slot_reservations` using `btree_gist` and `tstzrange`. | **MET** |
| **AC-05** | Error `23P01` Mapping | Translates PostgreSQL `exclusion_violation` to RFC 7807 HTTP 409 Conflict with suggested slots. | **MET** |
| **AC-06** | 15-Minute Reservation TTL | Dual-tier release (60s ARQ background sweeper + lazy query evaluation) liberating GiST partial index. | **MET** |
| **AC-07** | Booking Negotiation Workflow | Full 3-way protocol: accept, reject, counter-propose alternative times, client counter review. | **MET** |
| **AC-08** | Atomic Rescheduling Protocol | Two-phase transaction: reserves new slot and releases old slot atomically with cutoff window enforcement. | **MET** |
| **AC-09** | Cancellation Hooks & Reason Logging | Enforces `cancellation_cutoff_hours`, requires min 10-char reason, delegates refund execution to Group E. | **MET** |
| **AC-10** | Attendance & No-Show Hooks | Post-session marking (`attended`, `client_no_show`, `pro_no_show`) without hardcoded arbitrary penalties. | **MET** |
| **AC-11** | Tripartite Lifecycle Isolation | Complete decoupling of Booking, Payment Obligation, and Session states via Outbox domain events. | **MET** |
| **AC-12** | Zero Placeholder TODOs | Fully articulated specification with complete schemas, SQL, JSON envelopes, and state machines. | **MET** |
