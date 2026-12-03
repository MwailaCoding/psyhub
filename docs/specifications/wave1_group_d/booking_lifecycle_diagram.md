# Booking Lifecycle & State Machine Architecture Diagrams

**Document Identifier:** `PSYCHHUB-P6-WS08-DIAG-01`  
**Author:** Worker D-M2 (BE-WS08 Specification Engineer)  
**Governing Group:** Group D (Therapist-Client Relationships, Availability, Unified Booking, Live Telehealth & Recording)  
**Central Architectural Authority:** Agent 00 (Backend Lead / Chief Architect)  
**Parent Orchestrator:** `orchestrator_group_d` (`4ddafd6a-97b0-4de7-bef7-8188ec523880`)  
**Target Repository Path:** `docs/specifications/wave1_group_d/booking_lifecycle_diagram.md`  
**Timestamp:** 2026-11-10T16:15:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification)  
**Wave 1 Compliance:** Specification Only — Strict Phase 5 Schema Adherence, Zero Database Migrations, Zero Placeholder TODOs.

---

## 1. Executive Summary & Architectural Scope

This architectural document defines the complete state transitions, concurrency interactions, and operational sequence flows for the PsychHub **Unified Booking Engine (BE-WS08)**.

The specification incorporates:
1. **The Unified Booking State Machine**: Governing the `bookings` entity across both instant direct bookings (`direct_booking`) and professional-negotiated booking requests (`booking_request`).
2. **The Slot Reservation State Machine**: Governing the temporal locking entity `slot_reservations` under the PostgreSQL `btree_gist` exclusion constraint (`ex_slot_reservations_no_overlap`) with a 15-minute Time-To-Live (TTL).
3. **End-to-End Sequence Diagrams**: Detailed Mermaid sequence flows for direct booking, booking negotiation, concurrency collisions (PostgreSQL error `23P01`), atomic rescheduling, cancellation window enforcement, and TTL sweeper expiration.
4. **Strict Tripartite Decoupling Alignment**: Cross-domain state alignment matrix tracing the exact independent states of `bookings`, `financial_obligations` (Group E), and `sessions` (BE-WS09).

---

## 2. State Machine Diagrams & Transition Rules

### 2.1 Unified Booking State Machine (`bookings.status`)

The `bookings` table utilizes column `status: VARCHAR(32)` to model the entire booking lifecycle. The lifecycle harmonizes both direct bookings and negotiated requests within a single cohesive state engine.

```mermaid
stateDiagram-v2
    [*] --> pending_payment: Direct Booking Initiated (15m Hold Secured)
    [*] --> pending_acceptance: Booking Request Submitted (No Hold Yet)

    %% Direct Booking Branch
    pending_payment --> confirmed: payment.fulfilled Received (Within 15m)
    pending_payment --> cancelled: 15m Hold Expired / Payment Failed / Client Released

    %% Booking Request Branch
    pending_acceptance --> approved: Professional Accepts (15m Hold Secured)
    pending_acceptance --> rejected: Professional Declines
    pending_acceptance --> counter_proposed: Professional Proposes Alternative Times
    pending_acceptance --> cancelled: Client Withdraws Request / Request Timeout

    %% Negotiation Review Branch
    counter_proposed --> approved: Client Accepts Alternative (15m Hold Secured)
    counter_proposed --> rejected: Client Declines Alternative / Counter Timeout
    counter_proposed --> cancelled: Client Withdraws

    %% Post-Approval Payment Branch
    approved --> confirmed: payment.fulfilled Received (Within 15m)
    approved --> cancelled: 15m Hold Expired / Payment Failed

    %% Confirmed Lifecycle Branch
    confirmed --> rescheduled: Rescheduling Confirmed (New Slot Allocated)
    rescheduled --> confirmed: New Slot Active
    confirmed --> cancelled: Cancelled by Client / Professional (Window Evaluated)
    confirmed --> completed: Session Attended & Concluded
    confirmed --> no_show: Client / Professional Failed to Attend Session

    completed --> [*]
    cancelled --> [*]
    rejected --> [*]
    no_show --> [*]
```

---

### 2.2 Slot Reservation State Machine (`slot_reservations.status`)

The `slot_reservations` table models the physical locking intervals evaluated by the PostgreSQL GiST exclusion constraint `ex_slot_reservations_no_overlap`.

```mermaid
stateDiagram-v2
    [*] --> reserved: Hold Created (expires_at = NOW() + 15m)
    
    note right of reserved
      GiST Index: ACTIVE
      Interval [start, end) blocked
    end note

    reserved --> confirmed: payment.fulfilled Received
    
    note right of confirmed
      GiST Index: ACTIVE
      Permanent schedule commitment
    end note

    reserved --> released: User Cancels / Navigates Away
    reserved --> expired: 15-Minute TTL Elapses (Background Sweeper)
    
    confirmed --> released: Booking Rescheduled or Cancelled

    note right of released
      GiST Index: INACTIVE
      Partial index excludes status;
      interval immediately available
    end note

    note right of expired
      GiST Index: INACTIVE
      Partial index excludes status;
      interval immediately available
    end note

    released --> [*]
    expired --> [*]
```

---

### 2.3 Comprehensive State Transition Rules Matrix

| Current State | Trigger Event | Triggering Actor | Guard Conditions | Target State | Slot Reservation Side Effect | Outbox Domain Event |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `[*] (None)` | `reserve_slot` | Client | Service active; slot in working hours; no GiST conflict | `pending_payment` | Insert `slot_reservations` (`status='reserved'`, `expires_at=NOW()+15m`) | `psychhub.clinical.booking.reserved` |
| `[*] (None)` | `submit_request` | Client | Service active; within booking notice limits | `pending_acceptance` | None (No slot held yet) | `psychhub.clinical.booking.requested` |
| `pending_payment` | `payment.fulfilled` | System (Group E) | Payment settled within 15m TTL window | `confirmed` | Update `slot_reservations`: `status='confirmed'` | `psychhub.clinical.booking.confirmed` |
| `pending_payment` | `hold_expired` | System (Sweeper) | `NOW() > expires_at` without payment | `cancelled` | Update `slot_reservations`: `status='expired'` | `psychhub.clinical.booking.cancelled` |
| `pending_payment` | `cancel_checkout` | Client | User voluntarily releases checkout hold | `cancelled` | Update `slot_reservations`: `status='released'` | `psychhub.clinical.booking.cancelled` |
| `pending_acceptance` | `accept_request` | Professional | Assigned professional; target slot free (GiST verified) | `approved` | Insert `slot_reservations` (`status='reserved'`, `expires_at=NOW()+15m`) | `psychhub.clinical.booking.approved` |
| `pending_acceptance` | `reject_request` | Professional | Assigned professional; mandatory reason provided | `rejected` | None | `psychhub.clinical.booking.rejected` |
| `pending_acceptance` | `counter_propose` | Professional | Assigned professional; valid proposed interval | `counter_proposed` | None | `psychhub.clinical.booking.counter_proposed` |
| `pending_acceptance` | `request_timeout` | System (Cron) | Request unreviewed within 24h review window | `cancelled` | None | `psychhub.clinical.booking.cancelled` |
| `counter_proposed` | `accept_counter` | Client | Client user; counter-proposed slot free (GiST verified) | `approved` | Insert `slot_reservations` (`status='reserved'`, `expires_at=NOW()+15m`) | `psychhub.clinical.booking.approved` |
| `counter_proposed` | `decline_counter` | Client | Client user | `rejected` | None | `psychhub.clinical.booking.rejected` |
| `approved` | `payment.fulfilled` | System (Group E) | Payment settled within 15m TTL window | `confirmed` | Update `slot_reservations`: `status='confirmed'` | `psychhub.clinical.booking.confirmed` |
| `approved` | `hold_expired` | System (Sweeper) | `NOW() > expires_at` without payment | `cancelled` | Update `slot_reservations`: `status='expired'` | `psychhub.clinical.booking.cancelled` |
| `confirmed` | `reschedule` | Client / Pro | `NOW() <= start_time - CutoffHours`; new slot free | `rescheduled` $\rightarrow$ `confirmed` | Release old reservation; insert new reservation | `psychhub.clinical.booking.rescheduled` |
| `confirmed` | `cancel_booking` | Client / Pro | Mandatory cancellation reason provided | `cancelled` | Update `slot_reservations`: `status='released'` | `psychhub.clinical.booking.cancelled` |
| `confirmed` | `mark_completed` | Professional / System| Consultation concluded; actual times logged | `completed` | Retains `status='confirmed'` (historical) | `psychhub.clinical.booking.completed` |
| `confirmed` | `mark_no_show` | Professional / System| Scheduled start + 15m elapsed without participant join | `no_show` | Retains `status='confirmed'` (historical) | `psychhub.clinical.booking.no_show` |

---

## 3. End-to-End Sequence Diagrams

### 3.1 Direct Booking Happy Path Flow

This sequence models the complete lifecycle of an instant direct booking, including 15-minute slot reservation, PostgreSQL exclusion locking, Group E financial liability tracking, Safaricom M-Pesa STK push, asynchronous fulfillment, and BE-WS09 session provisioning.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client Browser
    participant API as BE-WS08 Booking Service
    participant DB as PostgreSQL Database
    participant GroupE as Group E Payment Service
    participant Daraja as Safaricom M-Pesa Gateway
    participant Outbox as outbox_events Table
    participant Relay as Outbox Poller Worker
    participant BE_WS09 as BE-WS09 Telehealth Service
    participant GroupF as Group F Notification Service

    Client->>API: 1. POST /api/v1/bookings/reserve (pro_id, service_id, start_time)
    activate API
    API->>DB: 2. BEGIN TRANSACTION
    API->>DB: 3. INSERT INTO slot_reservations (status='reserved', expires_at=NOW()+15m)
    Note over DB: GiST ex_slot_reservations_no_overlap asserts zero temporal collision
    API->>DB: 4. INSERT INTO bookings (booking_type='direct_booking', status='pending_payment')
    API->>DB: 5. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.reserved')
    API->>DB: 6. COMMIT
    API-->>Client: 7. 201 Created (booking_id, booking_reference, expires_at, 15m TTL)
    deactivate API

    Relay->>Outbox: 8. Poll pending events
    Relay->>GroupE: 9. Dispatch event: psychhub.clinical.booking.reserved
    GroupE->>DB: 10. INSERT INTO financial_obligations (target_type='booking', target_id=booking_id, amount_due, due_date=NOW()+15m)

    Client->>GroupE: 11. POST /api/v1/payments/initiate (obligation_id, phone_number)
    GroupE->>Daraja: 12. Trigger M-Pesa Express STK Push
    Daraja-->>Client: 13. STK Prompt on Mobile Handset
    Client->>Daraja: 14. Client enters PIN & authorizes payment

    Daraja->>GroupE: 15. HTTPS Callback: ResultCode=0 (Payment Successful)
    activate GroupE
    GroupE->>DB: 16. BEGIN TRANSACTION
    GroupE->>DB: 17. INSERT INTO payments (status='completed', payment_reference)
    GroupE->>DB: 18. INSERT INTO payment_allocations (allocated_amount=price)
    GroupE->>DB: 19. UPDATE financial_obligations SET status='paid', amount_paid=price
    GroupE->>DB: 20. INSERT INTO outbox_events (event_type='payment.fulfilled', target_id=booking_id)
    GroupE->>DB: 21. COMMIT
    deactivate GroupE

    Relay->>Outbox: 22. Poll pending events
    Relay->>API: 23. Dispatch CloudEvent: payment.fulfilled
    activate API
    API->>DB: 24. BEGIN TRANSACTION
    API->>DB: 25. UPDATE bookings SET status='confirmed' WHERE id=booking_id
    API->>DB: 26. UPDATE slot_reservations SET status='confirmed' WHERE id=res_id
    API->>BE_WS09: 27. provision_clinical_session(booking_id)
    BE_WS09->>DB: 28. INSERT INTO sessions (booking_id, session_status='scheduled')
    BE_WS09->>DB: 29. INSERT INTO video_meetings (session_id, room_name=random_token)
    API->>DB: 30. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.confirmed')
    API->>DB: 31. COMMIT
    deactivate API

    Relay->>GroupF: 32. Dispatch event: psychhub.clinical.booking.confirmed
    GroupF-->>Client: 33. Notification: Booking Confirmed (Email & In-App)
    GroupF-->>Professional: 34. Notification: New Confirmed Appointment (Email & In-App)
```

---

### 3.2 Booking Request & Negotiation Flow (Counter-Proposal Path)

This sequence models an asynchronous booking request where the professional cannot meet at the requested time, issues a counter-proposal with alternative times, and the client accepts.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client
    participant API as BE-WS08 Booking Service
    participant DB as PostgreSQL Database
    actor Professional as Professional Therapist
    participant GroupE as Group E Payment Service
    participant GroupF as Group F Notifications

    Client->>API: 1. POST /api/v1/bookings/request (pro_id, service_id, requested_start)
    API->>DB: 2. INSERT INTO bookings (booking_type='booking_request', status='pending_acceptance', slot_reservation_id=NULL)
    API->>DB: 3. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.requested')
    API-->>Client: 4. 201 Created (status='pending_acceptance', reference)

    GroupF-->>Professional: 5. Notification: New Booking Request Pending Review

    Professional->>API: 6. POST /api/v1/bookings/{id}/counter-propose (proposed_start_time, note)
    activate API
    API->>DB: 7. UPDATE bookings SET status='counter_proposed', start_time=proposed_start, cancellation_reason=note
    API->>DB: 8. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.counter_proposed')
    API-->>Professional: 9. 200 OK (status='counter_proposed')
    deactivate API

    GroupF-->>Client: 10. Notification: Alternative Time Proposed by Therapist

    Client->>API: 11. POST /api/v1/bookings/{id}/counter/accept
    activate API
    API->>DB: 12. BEGIN TRANSACTION
    API->>DB: 13. INSERT INTO slot_reservations (status='reserved', expires_at=NOW()+15m)
    Note over DB: GiST constraint locks counter-proposed slot
    API->>DB: 14. UPDATE bookings SET status='approved', slot_reservation_id=res.id
    API->>DB: 15. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.approved')
    API->>DB: 16. COMMIT
    API-->>Client: 17. 200 OK (status='approved', 15m hold secured)
    deactivate API

    GroupE->>DB: 18. INSERT INTO financial_obligations (target_type='booking', due_date=NOW()+15m)
    Note over Client,GroupE: Client completes payment settlement via M-Pesa
    GroupE->>API: 19. CloudEvent: payment.fulfilled
    API->>DB: 20. UPDATE bookings SET status='confirmed'
    API->>DB: 21. UPDATE slot_reservations SET status='confirmed'
    API->>DB: 22. Provision BE-WS09 Session
```

---

### 3.3 Concurrency Double-Booking Conflict Resolution Flow

This sequence models two concurrent clients attempting to reserve the identical time window for the same practitioner, proving PostgreSQL error `23P01` handling.

```mermaid
sequenceDiagram
    autonumber
    actor Client1 as Client 1 (Winner)
    actor Client2 as Client 2 (Loser)
    participant API as BE-WS08 Booking Service
    participant DB as PostgreSQL Database Engine

    Note over Client1,Client2: Both clients select 10:00 - 11:00 AM for Dr. Kamau at the exact same millisecond

    par Client 1 Request
        Client1->>API: POST /bookings/reserve [10:00, 11:00)
        API->>DB: Tx 1: BEGIN TRANSACTION
        API->>DB: Tx 1: INSERT INTO slot_reservations [10:00, 11:00)
    and Client 2 Request
        Client2->>API: POST /bookings/reserve [10:00, 11:00)
        API->>DB: Tx 2: BEGIN TRANSACTION
        API->>DB: Tx 2: INSERT INTO slot_reservations [10:00, 11:00)
    end

    Note over DB: PostgreSQL GiST Index Evaluates ex_slot_reservations_no_overlap

    DB-->>API: Tx 1: Tuple written to WAL, Lock Acquired
    API->>DB: Tx 1: INSERT INTO bookings, COMMIT
    API-->>Client1: 201 Created (Booking Reserved, 15m Hold Active)

    DB-->>API: Tx 2: EXCLUSION COLLISION DETECTED!
    Note over DB: PostgreSQL raises error 23P01 (exclusion_violation)
    API->>DB: Tx 2: ROLLBACK
    activate API
    API->>API: Catch IntegrityError -> Map 23P01 to SlotUnavailableConflictException
    API->>DB: SELECT next 3 available candidate slots for Dr. Kamau
    DB-->>API: Returns [11:15, 12:05), [13:00, 13:50), [14:00, 14:50)
    API-->>Client2: HTTP 409 Conflict (SLOT_ALREADY_RESERVED + Suggested Slots)
    deactivate API
```

---

### 3.4 Rescheduling Flow with Cutoff Window Enforcement

This sequence models an atomic rescheduling operation. If the requested replacement slot is unavailable, the transaction rolls back, preserving the original booking intact.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client
    participant API as BE-WS08 Booking Service
    participant DB as PostgreSQL Database
    participant BE_WS09 as BE-WS09 Telehealth Service
    participant GroupF as Group F Notifications

    Client->>API: 1. POST /api/v1/bookings/{id}/reschedule (new_start_time, reason)
    activate API
    API->>DB: 2. SELECT * FROM bookings WHERE id=booking_id
    DB-->>API: 3. Return booking (status='confirmed', start_time)

    API->>API: 4. Assert: NOW() <= booking.start_time - 24 Hours
    Note over API: Cutoff check passed: request is 72 hours before session

    API->>DB: 5. BEGIN TRANSACTION
    API->>DB: 6. INSERT INTO slot_reservations (pro_id, new_start, new_end, status='reserved')
    Note over DB: GiST check: Verifies new slot has zero overlap

    alt New Slot is Available
        DB-->>API: 7. New slot_reservations inserted successfully
        API->>DB: 8. UPDATE slot_reservations SET status='released' WHERE id=old_res_id
        API->>DB: 9. UPDATE bookings SET start_time=new_start, end_time=new_end, slot_reservation_id=new_res_id
        API->>BE_WS09: 10. update_session_schedule(booking_id, new_start, new_end)
        BE_WS09->>DB: 11. UPDATE sessions SET scheduled_start=new_start
        API->>DB: 12. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.rescheduled')
        API->>DB: 13. COMMIT
        API-->>Client: 14. 200 OK (status='confirmed', updated timestamps)
        GroupF-->>Client: 15. Notification: Appointment Rescheduled
        GroupF-->>Professional: 16. Notification: Appointment Rescheduled
    else New Slot Conflicts (Error 23P01)
        DB-->>API: 17. ERROR 23P01 (exclusion_violation)
        API->>DB: 18. ROLLBACK
        Note over DB: Original slot reservation and booking remain 100% untouched!
        API-->>Client: 19. HTTP 409 Conflict (Target Reschedule Slot Unavailable)
    end
    deactivate API
```

---

### 3.5 Cancellation & Slot Release Flow

This sequence models client cancellation, verifying cancellation cutoff policies, releasing the GiST exclusion hold, cancelling downstream sessions, and emitting domain events for Group E financial disposition.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client
    participant API as BE-WS08 Booking Service
    participant DB as PostgreSQL Database
    participant BE_WS09 as BE-WS09 Telehealth Service
    participant GroupE as Group E Payment Service
    participant GroupF as Group F Notifications

    Client->>API: 1. POST /api/v1/bookings/{id}/cancel (cancellation_reason)
    activate API
    API->>DB: 2. SELECT * FROM bookings WHERE id=booking_id
    DB-->>API: 3. Return booking record

    API->>API: 4. Evaluate Policy Hook: Calculate hours_before_session
    Note over API: hours_before = 48.0 hrs >= 24.0 hr cutoff -> refund_eligibility = 'full_refund'

    API->>DB: 5. BEGIN TRANSACTION
    API->>DB: 6. UPDATE bookings SET status='cancelled', cancellation_reason=reason
    API->>DB: 7. UPDATE slot_reservations SET status='released' WHERE id=slot_res_id
    Note over DB: Partial index predicate drops row: slot is immediately liberated!
    API->>BE_WS09: 8. cancel_session(booking_id)
    BE_WS09->>DB: 9. UPDATE sessions SET session_status='cancelled'
    API->>DB: 10. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.cancelled', refund_eligibility='full_refund')
    API->>DB: 11. COMMIT
    API-->>Client: 12. 200 OK (status='cancelled', refund_eligibility='full_refund')
    deactivate API

    GroupE->>GroupE: 13. Consume booking.cancelled event
    Note over GroupE: Group E executes ledger entries & schedules M-Pesa B2C refund
    GroupF-->>Client: 14. Notification: Booking Cancelled (Refund details included)
    GroupF-->>Professional: 15. Notification: Booking Cancelled (Slot reopened)
```

---

### 3.6 15-Minute TTL Expiration & Sweeper Release Flow

This sequence models the background expiration of an unpaid slot hold, liberating the GiST index without deleting records.

```mermaid
sequenceDiagram
    autonumber
    participant Sweeper as ARQ Background Sweeper Worker
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events Table
    participant GroupE as Group E Obligation Service
    participant GroupF as Group F Notifications

    Note over Sweeper: Sweeper wakes up on 60-second cron schedule
    Sweeper->>DB: 1. SELECT id FROM slot_reservations WHERE status='reserved' AND expires_at < NOW() FOR UPDATE SKIP LOCKED
    DB-->>Sweeper: 2. Returns expired hold IDs: [res_uuid_101, res_uuid_102]

    activate Sweeper
    Sweeper->>DB: 3. BEGIN TRANSACTION
    Sweeper->>DB: 4. UPDATE slot_reservations SET status='expired' WHERE id IN (...)
    Note over DB: GiST partial index immediately stops matching: slots are now free!
    Sweeper->>DB: 5. UPDATE bookings SET status='cancelled', cancellation_reason='Reservation hold expired without payment' WHERE slot_reservation_id IN (...)
    Sweeper->>DB: 6. INSERT INTO outbox_events (event_type='psychhub.clinical.booking.expired')
    Sweeper->>DB: 7. COMMIT
    deactivate Sweeper

    GroupE->>DB: 8. Consume booking.expired event -> UPDATE financial_obligations SET status='cancelled'
    GroupF-->>Client: 9. In-App Notification: Reservation Hold Expired
```

---

## 4. Tripartite Lifecycle Decoupling Alignment Matrix

The following matrix formally specifies the synchronized states of the three decoupled domain lifecycles across every major milestone in the appointment journey:

| Milestone / Event | 1. Booking State (`bookings.status`) | 2. Payment Obligation State (`financial_obligations.status`) | 3. Live Session State (`sessions.session_status`) | Architectural Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Direct Booking Hold Created** | `pending_payment` | `pending` | *(No record exists)* | Slot held in `slot_reservations` (`status='reserved'`). No clinical session provisioned. |
| **Booking Request Submitted** | `pending_acceptance` | *(No obligation exists)* | *(No record exists)* | Therapist notified. No slot held; no financial liability created. |
| **Booking Request Countered** | `counter_proposed` | *(No obligation exists)* | *(No record exists)* | Client evaluates proposed alternative times. |
| **Booking Request Accepted** | `approved` | `pending` | *(No record exists)* | 15-minute slot hold secured. Payment obligation generated. |
| **Payment Completed (M-Pesa)** | `confirmed` | `paid` | `scheduled` | Downstream clinical session provisioned. Video meeting room generated. |
| **Hold Expired (Unpaid)** | `cancelled` | `cancelled` | *(No record exists)* | Slot reservation transitions to `expired`. Obligation cancelled. |
| **Rescheduled (> 24h)** | `confirmed` | `paid` | `scheduled` (Updated Times) | Atomic slot swap. No change to payment obligation. |
| **Cancelled (> 24h Window)** | `cancelled` | `refunded` (or credit) | `cancelled` | Slot released. Group E posts reversal ledger entries. |
| **Cancelled (< 24h Late)** | `cancelled` | `paid` (Forfeited) | `cancelled` | Slot released. Late cancellation fee retained per policy. |
| **Consultation Started** | `confirmed` | `paid` | `active` | Participants in room; `actual_start` logged in session. |
| **Consultation Concluded** | `completed` | `paid` (Settled) | `completed` | Session completed. Professional earnings eligible for payout. |
| **Client No-Show** | `no_show` | `paid` (Settled/Forfeited) | `no_show` | Documented non-attendance. Group E handles financial disposition. |
| **Recording Fails Mid-Session** | `completed` | `paid` (Settled) | `completed` | **Invariant**: Recording failure does NOT invalidate clinical session. |
