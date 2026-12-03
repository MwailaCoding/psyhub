# Availability and Slot Reservation Architecture

**Document Identifier:** `PSYCHHUB-P6-WS08-ARCH-01`  
**Author:** Worker D-M2 (BE-WS08 Specification Engineer)  
**Governing Group:** Group D (Therapist-Client Relationships, Availability, Unified Booking, Live Telehealth & Recording)  
**Central Architectural Authority:** Agent 00 (Backend Lead / Chief Architect)  
**Parent Orchestrator:** `orchestrator_group_d` (`4ddafd6a-97b0-4de7-bef7-8188ec523880`)  
**Target Repository Path:** `docs/specifications/wave1_group_d/availability_and_slot_reservation_architecture.md`  
**Timestamp:** 2026-11-10T16:30:00Z  
**Integrity Mode:** Development (Authoritative Engineering Specification)  
**Wave 1 Compliance:** Specification Only — Strict Phase 5 Schema Adherence, Zero Database Migrations, Zero Placeholder TODOs.

---

## 1. Executive Summary & Architectural Invariants

### 1.1 Objective
This document provides the definitive architectural specification for **Temporal Availability Calculation and Slot Reservation Concurrency** within the PsychHub digital mental health platform (BE-WS08). It specifies the mathematical interval algebra, application-layer availability calculation algorithms, PostgreSQL Generalized Search Tree (GiST) exclusion constraint mechanisms, and the 15-minute Time-To-Live (TTL) reservation hold state machine.

### 1.2 Core Architectural Invariants
1. **Application-Layer Availability Committed to Relational Reservations**:
   In Phase 5 database modeling, there are **no dedicated physical tables** for `working_hours`, `availability_rules`, `time_slots`, `buffers`, or `overrides`. Availability is calculated dynamically at the application tier from professional profile configuration and committed to physical intervals in table `slot_reservations`.
2. **PostgreSQL-Exclusive Concurrency Enforcement**:
   Temporal double-booking is prevented exclusively at the database engine level via the Phase 5 PostgreSQL exclusion constraint `ex_slot_reservations_no_overlap` on table `slot_reservations` using the `btree_gist` extension. No application-level locking (e.g. Redis distributed locks or in-memory mutexes) is relied upon as the authoritative source of truth.
3. **Half-Open Interval Semantics**:
   All scheduling intervals operate under PostgreSQL `tstzrange` canonical half-open bounds: inclusive lower bound, exclusive upper bound ($[start, end)$). Back-to-back appointments sharing exact boundary points (e.g., $[10:00, 11:00)$ and $[11:00, 12:00)$) do not overlap.
4. **Zero-Deletion Partial Index Liberation**:
   The exclusion constraint enforces a partial predicate: `WHERE (status IN ('reserved', 'confirmed'))`. Transitioning a reservation to `status = 'released'` or `status = 'expired'` automatically removes the row from the GiST index, immediately liberating the calendar slot without requiring SQL `DELETE` operations.
5. **Deterministic 15-Minute Reservation TTL**:
   A slot reservation hold persists for exactly 900 seconds ($15\text{ minutes}$). Expired holds are reaped via a dual-tier strategy combining an asynchronous 60-second background sweeper worker with lazy on-demand reaping during availability queries.

---

## 2. Mathematical Model of Temporal Availability & Interval Algebra

### 2.1 Formal Time Representation
Let time be modeled as a continuous, ordered domain of UTC timestamps $t \in \mathbb{T}$, where $\mathbb{T}$ represents `TIMESTAMPTZ` with microsecond resolution.

A scheduling interval $I$ is defined as a half-open subset of $\mathbb{T}$:
$$I = [t_{\text{start}}, t_{\text{end}}) = \{ t \in \mathbb{T} \mid t_{\text{start}} \le t < t_{\text{end}} \}$$
where $t_{\text{end}} > t_{\text{start}}$, satisfying the database check constraint `ck_slot_res_duration`.

The length of interval $I$, denoted $|I|$, is:
$$|I| = t_{\text{end}} - t_{\text{start}}$$

### 2.2 Interval Overlap Operator ($\&\&$)
Two intervals $I_1 = [s_1, e_1)$ and $I_2 = [s_2, e_2)$ overlap ($I_1 \ \&\& \ I_2$) if and only if their intersection is non-empty:
$$I_1 \ \&\& \ I_2 \iff [s_1, e_1) \cap [s_2, e_2) \ne \emptyset \iff \max(s_1, s_2) < \min(e_1, e_2)$$

#### Theorem 1 (Boundary Non-Collision):
*Let $I_1 = [s_1, e_1)$ and $I_2 = [s_2, e_2)$ be two intervals such that $e_1 = s_2$ (adjacent intervals). Then $I_1$ and $I_2$ do not overlap.*

**Proof**:
$$\max(s_1, s_2) = s_2 = e_1$$
$$\min(e_1, e_2) = e_1$$
The overlap condition requires:
$$\max(s_1, s_2) < \min(e_1, e_2) \implies e_1 < e_1$$
This is a strict inequality that evaluates to $\mathbf{FALSE}$. Therefore, $I_1 \cap I_2 = \emptyset$.  
$\blacksquare$

*Significance*: An appointment ending at 11:00 AM UTC and a subsequent appointment starting at 11:00 AM UTC can be inserted into `slot_reservations` concurrently without violating `ex_slot_reservations_no_overlap`.

---

### 2.3 Working Hours, Durations & Buffer Interval Algebra

Each professional $P \in \mathbb{P}$ maintains an operational schedule configuration:
1. **Weekly Recurring Template ($\mathcal{W}_P$)**: A set of local time blocks for each day of the week $d \in \{0, \dots, 6\}$:
   $$\mathcal{W}_P(d) = \bigcup_{k} [w_{\text{start}, k}, w_{\text{end}, k})$$
2. **Consultation Service Duration ($D_S$)**: Duration in minutes for service $S \in \mathbb{S}$ ($D_S > 0$, from `professional_services.duration_minutes`).
3. **Inter-Session Buffer Interval ($B_P$)**: Minimum rest/administrative gap required between sessions (e.g., 10 or 15 minutes).
4. **Calendar Overrides ($\mathcal{O}_P$)**: Blackout intervals where the professional is unavailable:
   $$\mathcal{O}_P = \bigcup_{m} [o_{\text{start}, m}, o_{\text{end}, m})$$

#### Total Blocked Reservation Interval:
When a client books service $S$ starting at $t_{\text{start}}$, the interval committed to `slot_reservations` incorporates the post-session buffer:
$$I_{\text{reservation}} = [t_{\text{start}}, t_{\text{start}} + D_S + B_P)$$
While the clinical consultation presented to the client and session manager is:
$$I_{\text{clinical}} = [t_{\text{start}}, t_{\text{start}} + D_S)$$

*Architectural Benefit*: Committing $I_{\text{reservation}}$ to PostgreSQL guarantees that the buffer interval is physically protected by the GiST exclusion constraint. No subsequent client can reserve a slot during the clinician's buffer time.

---

### 2.4 Discrete Candidate Slot Generation Algorithm

To calculate available slots for professional $P$ and service $S$ over query window $[T_A, T_B)$:

```
Algorithm 1: Dynamic Candidate Slot Generation
Input:
  P: Professional Profile ID
  S: Service ID (with duration D_S)
  T_A, T_B: Query range in UTC
  Timezone_P: Professional local timezone (e.g., 'Africa/Nairobi')
  B_P: Buffer duration in minutes
  Notice_Min: Minimum advance notice in hours (default 2h)

Output:
  AvailableSlots: Ordered list of available start timestamps

1.  T_Earliest = max(T_A, NOW() + Notice_Min)
2.  WorkingBlocks = []
3.  For each calendar day Day in [T_Earliest, T_B] according to Timezone_P:
4.      TemplateBlocks = GetWeeklyTemplate(P, Day.DayOfWeek)
5.      For each block [LocalStart, LocalEnd) in TemplateBlocks:
6.          UTCBlock = ConvertToUTC(Day, LocalStart, LocalEnd, Timezone_P)
7.          WorkingBlocks.append(UTCBlock)
8.
9.  Overrides = FetchOverrides(P, T_Earliest, T_B)
10. ValidWorkingIntervals = WorkingBlocks \ Overrides
11.
12. SlotLength = D_S + B_P
13. CandidateSlots = []
14. For each interval [W_start, W_end) in ValidWorkingIntervals:
15.     Current = W_start
16.     While Current + D_S <= W_end:
17.         CandidateSlots.append([Current, Current + SlotLength))
18.         Current = Current + SlotLength  // Grid discretization
19.
20. ActiveReservations = Query:
21.     SELECT tstzrange(start_time, end_time)
22.     FROM slot_reservations
23.     WHERE professional_profile_id = P
24.       AND status IN ('reserved', 'confirmed')
25.       AND tstzrange(start_time, end_time) && tstzrange(T_Earliest, T_B);
26.
27. AvailableSlots = []
28. For each candidate [C_start, C_end) in CandidateSlots:
29.     Collision = False
30.     For each reserved [R_start, R_end) in ActiveReservations:
31.         If [C_start, C_end) && [R_start, R_end):
32.             Collision = True
33.             Break
34.     If NOT Collision:
35.         AvailableSlots.append(C_start)
36.
37. Return AvailableSlots
```

---

## 3. PostgreSQL GiST Exclusion Constraint Deep Dive

### 3.1 DDL Analysis & Physical Implementation
The exclusion constraint was established in migration `031e6e8c762e_initial_schema.py` (lines 1297–1309):

```sql
-- Step 1: Enable prerequisite extensions
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Step 2: Establish exclusion constraint
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

### 3.2 Constraint Components & Relational Semantics

| Component | Parameter | Technical Function |
| :--- | :--- | :--- |
| **`EXCLUDE USING gist`** | Generalized Search Tree | Builds an R-Tree-like hierarchical bounding box index over interval ranges. |
| **`professional_profile_id WITH =`** | Scalar UUID Equality | Enabled by `btree_gist`. Partitions the GiST index by therapist ID. Two reservations for different professionals never collide. |
| **`tstzrange(start_time, end_time) WITH &&`** | Range Overlap Operator | Dynamically evaluates timestamps with time zones. Raises exclusion violation if any shared time point exists within the same professional partition. |
| **`WHERE (status IN ('reserved', 'confirmed'))`** | Partial Index Predicate | Restricts index footprint exclusively to active holds and confirmed bookings. Releases and expirations bypass index evaluation entirely. |

### 3.3 Exclusion Violation Handling & Error Translation Flow
When two concurrent database connections attempt to commit overlapping intervals:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ 1. Client B executes:                                                                  │
│    INSERT INTO slot_reservations (professional_profile_id, start_time, end_time, ...)   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. PostgreSQL Storage Engine evaluates GiST leaf pages:                                │
│    Detected existing tuple where professional_profile_id = P                           │
│    AND tstzrange(start_time, end_time) && NEW.tstzrange                                 │
│    AND status IN ('reserved', 'confirmed')                                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. PostgreSQL Engine raises:                                                           │
│    SQLState: 23P01 (exclusion_violation)                                               │
│    Constraint: "ex_slot_reservations_no_overlap"                                       │
│    Detail: Key (professional_profile_id, tstzrange(start_time, end_time))=(..., ...)   │
│            conflicts with existing key (..., ...).                                     │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 4. SQLAlchemy ORM re-wraps exception:                                                  │
│    sqlalchemy.exc.IntegrityError: (psycopg.errors.ExclusionViolation) 23P01              │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 5. BE-WS08 Service Layer catches IntegrityError:                                       │
│    Inspects exc.orig.pgcode == '23P01' or 'ex_slot_reservations_no_overlap' in str(exc)│
│    Executes transaction rollback: session.rollback()                                   │
│    Raises domain exception: SlotUnavailableConflictException                           │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 6. FastAPI Global Exception Handler serializes response:                               │
│    HTTP Status: 409 Conflict                                                           │
│    Content-Type: application/problem+json (RFC 7807)                                   │
│    Payload: includes suggested alternative available slots                             │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. 15-Minute Slot Reservation Engine & TTL Expiration Architecture

### 4.1 Reservation Lifecycle State Machine
Every reservation row in `slot_reservations` transitions deterministically through four states:

```mermaid
stateDiagram-v2
    [*] --> reserved: Hold Created (expires_at = NOW() + 15m)
    reserved --> confirmed: payment.fulfilled Event
    reserved --> released: Client Releases Hold (Cart Navigation)
    reserved --> expired: 15-Minute TTL Elapses (Background Sweeper)
    confirmed --> released: Booking Rescheduled or Cancelled

    note right of reserved
      GiST Index: ACTIVE
    end note
    note right of confirmed
      GiST Index: ACTIVE
    end note
    note right of released
      GiST Index: INACTIVE (Liberated)
    end note
    note right of expired
      GiST Index: INACTIVE (Liberated)
    end note
```

### 4.2 Dual-Tier Expiration Release Architecture
To guarantee that abandoned holds do not lock calendars, BE-WS08 deploys a **dual-tier expiration architecture**:

```
                              ┌─────────────────────────────┐
                              │     Client Abandons Hold    │
                              │    (Closes browser window)  │
                              └──────────────┬──────────────┘
                                             │
                       ┌─────────────────────┴─────────────────────┐
                       ▼                                           ▼
          [Tier 1: Background Sweeper]                [Tier 2: Lazy Query Reaping]
          (ARQ Cron Worker every 60s)                 (On-Demand Slot Evaluation)
                       │                                           │
                       ▼                                           ▼
          SELECT id FOR UPDATE SKIP LOCKED            Incoming client queries slots:
          WHERE status = 'reserved'                   Filter ignores expired holds:
            AND expires_at < NOW()                     expires_at < NOW()
                       │                                           │
                       ▼                                           ▼
          UPDATE slot_reservations                    If exact hold requested:
          SET status = 'expired'                      Atomically transition to 'expired'
                       │                              before inserting new hold
                       ▼                                           │
          GiST partial index drops row                             ▼
          Slot immediately available                  Zero 409 false-positives
```

#### Tier 1: Asynchronous Background Sweeper Engine
- **Worker**: ARQ Redis Task Runner (`psychhub_jobs`).
- **Schedule**: Executes on a 60-second cron schedule.
- **SQL Execution**:
  ```sql
  WITH expired_holds AS (
      SELECT id, professional_profile_id
      FROM slot_reservations
      WHERE status = 'reserved'
        AND expires_at < NOW()
      ORDER BY expires_at ASC
      LIMIT 200
      FOR UPDATE SKIP LOCKED
  )
  UPDATE slot_reservations sr
  SET status = 'expired'
  FROM expired_holds eh
  WHERE sr.id = eh.id;
  ```
- **Concurrency Safety**: `FOR UPDATE SKIP LOCKED` guarantees that across multi-replica worker deployments, worker nodes never contend or deadlock on identical rows.

#### Tier 2: Lazy On-Demand Reaping
- When a client queries available slots via `GET /api/v1/availability/professionals/{id}/slots`, the candidate slot intersection query applies:
  ```sql
  WHERE status = 'confirmed' 
     OR (status = 'reserved' AND expires_at >= NOW())
  ```
- This ensures that even in the 0–59 second window before the background sweeper runs, expired holds are never reported as unavailable to prospective clients.

### 4.3 Late Payment Race Condition Handling
In mobile money systems like Safaricom M-Pesa, SMS delays or delayed user PIN entry can cause payment callbacks to arrive **after** the 15-minute hold has expired:

```
Time T_0: Hold created for Slot [10:00, 11:00) with expires_at = T_0 + 15m
Time T_15: Sweeper marks hold 'expired'. Slot returns to public availability.
Time T_16: M-Pesa webhook arrives (payment.fulfilled).
```

#### Deterministic Resolution Protocol:
1. **Acquire Row Lock**: The callback handler opens a transaction and acquires an exclusive lock on the booking record:
   ```sql
   SELECT * FROM bookings WHERE id = :booking_id FOR UPDATE;
   ```
2. **Evaluate Slot Availability**:
   Query `slot_reservations` to check if a competing client has reserved or confirmed the interval $[10:00, 11:00)$ in the interim.
3. **Branch A (Slot is Still Free)**:
   - Insert new `slot_reservations` tuple with `status = 'confirmed'`.
   - Update `bookings.status = 'confirmed'`.
   - Provision `sessions` record via BE-WS09.
   - Emit `psychhub.clinical.booking.confirmed`.
4. **Branch B (Slot Was Claimed by Competing Client)**:
   - **Do NOT double-book**. The GiST exclusion constraint must never be circumvented.
   - Leave competing reservation active.
   - Mark the late payment as `unallocated_payment` in Group E.
   - Emit Outbox event `psychhub.clinical.booking.expired_payment_conflict`.
   - Group E initiates an automated M-Pesa B2C reversal refund or credits the client's platform wallet balance.
   - Dispatches high-priority notification to client offering priority re-booking on adjacent slots.

---

## 5. Multi-Client Concurrency Scenarios & Race Condition Proofs

### Scenario 1: Exact Millisecond Hold Race
- **Setup**: Client 1 and Client 2 simultaneously attempt to reserve $[10:00, 11:00)$ for Therapist A.
- **Execution**:
  - Connection 1 and Connection 2 issue concurrent `INSERT` statements within independent transactions.
  - PostgreSQL's GiST index locks the corresponding index page.
  - Connection 1 is serialized first: tuple written to Write-Ahead Log (WAL), index entry added.
  - Connection 2 is serialized second: index checks leaf entries, detects overlap with Connection 1's tuple.
  - PostgreSQL immediately raises error `23P01` (`exclusion_violation`) on Connection 2.
  - Connection 2 rolls back cleanly. Client 2 receives HTTP `409 Conflict`.
- **Integrity Guarantee**: Exactly one client secures the slot; zero possibility of phantom holds.

### Scenario 2: Overlapping Partial Intervals
- **Setup**: Therapist A offers 50-minute individual therapy and 90-minute couples therapy.
  - Client 1 attempts to reserve couples session $[14:00, 15:30)$.
  - Client 2 attempts to reserve individual session $[15:00, 15:50)$.
- **Execution**:
  - The overlap evaluation:
    $$\max(14:00, 15:00) < \min(15:30, 15:50) \implies 15:00 < 15:30 \implies \mathbf{TRUE}$$
  - PostgreSQL GiST exclusion detects collision despite distinct durations and distinct service IDs.
  - Second transaction is rejected with error `23P01`.
- **Integrity Guarantee**: Arbitrary service durations are safely governed under a single unified exclusion index.

### Scenario 3: Cross-Therapist Concurrent Reservations
- **Setup**: Client 1 reserves $[10:00, 11:00)$ for Therapist A. Client 2 reserves $[10:00, 11:00)$ for Therapist B at the same time.
- **Execution**:
  - GiST index evaluates `professional_profile_id WITH =`.
  - Because `Therapist_A_UUID != Therapist_B_UUID`, the equality operator evaluates to `FALSE`.
  - Both insertions succeed concurrently without contention or row-level locking delays.
- **Integrity Guarantee**: The database scales horizontally across thousands of distinct professionals.

### Scenario 4: Professional Calendar Mutation During Active Hold
- **Setup**: Client 1 holds $[10:00, 11:00)$ in `reserved` status. Therapist A logs in and modifies recurring working hours to end at 10:00 AM.
- **Execution**:
  - Working hours are evaluated at the application tier during candidate slot generation.
  - The already-committed `slot_reservations` row remains in PostgreSQL.
  - Client 1 completes payment within 15 minutes $\rightarrow$ booking transitions to `confirmed`.
  - The confirmed booking is honored. The therapist's updated hours apply strictly to **future** candidate slot generation.
- **Integrity Guarantee**: In-flight checkout holds are protected against administrative schedule mutations.

### Scenario 5: Timezone Offset Shifts & Normalization
- **Setup**: Client resides in London (GMT/BST, UTC+0 / UTC+1). Therapist resides in Nairobi (EAT, UTC+3, no daylight savings).
- **Execution**:
  - Client selects "10:00 AM London Time" (09:00 UTC during BST).
  - Backend normalizes client input to UTC `TIMESTAMPTZ` (`2026-11-15T09:00:00Z`).
  - Database stores exclusively UTC timestamps.
  - Nairobi therapist views appointment as 12:00 PM EAT (`09:00 + 3h`).
- **Integrity Guarantee**: Zero daylight-savings drift or ambiguous scheduling offsets.

---

## 6. Idempotency & API Guardrails

To prevent duplicate reservation holds resulting from network retries or double-clicks:

### 6.1 Idempotency Key Specification
Clients submitting `POST /api/v1/bookings/reserve` must provide an `Idempotency-Key` HTTP header or payload parameter (UUID v4 or deterministic client-generated string):

```text
POST /api/v1/bookings/reserve
Idempotency-Key: c9b2f6d0-4a8e-4f71-8b3a-2a1d0f5e7c8b
```

### 6.2 Idempotency Evaluation Protocol
1. **Cache Inspection**:
   - Check Redis key `idempotency:reserve:{user_id}:{idempotency_key}`.
   - If key exists and status is `completed`, return cached response payload directly with header `X-Cache-Lookup: HIT`.
2. **Atomic Execution**:
   - If key does not exist, set key with status `in_progress` and 60-second TTL.
   - Execute database transaction (`INSERT slot_reservations`, `INSERT bookings`).
   - On commit, update Redis key with status `completed`, serializing the JSON response with 900-second TTL (matching the 15-minute hold).
3. **Crash Recovery**:
   - If transaction fails or rolls back, delete Redis idempotency key, allowing immediate client retry.

---

## 7. Verification, Testing & Forensic Audit Matrix

In strict accordance with the mandatory integrity mandate and Group G verification protocols:

### 7.1 PostgreSQL-Exclusive Verification Mandate
- **Rule**: Tests proving double-booking prevention **MUST** execute against a live PostgreSQL 16+ instance with `btree_gist` enabled.
- **Prohibition**: SQLite does not support the `EXCLUDE USING gist` clause or range types (`tstzrange`). Tests running against SQLite will silently pass overlapping intervals and are explicitly invalid as proof of concurrency correctness.

### 7.2 Core Verification Test Scenarios (`database/tests/concurrency/test_booking_slot_exclusion.py`)

| Test Identifier | Test Description | Expected Assertion |
| :--- | :--- | :--- |
| `test_slot_reservation_no_overlap_same_professional` | Two concurrent sessions insert identical $[T_1, T_2)$ for same professional. | 1st commits; 2nd raises `IntegrityError` with code `23P01`. |
| `test_slot_reservation_partial_overlap` | Session 1 inserts $[10:00, 11:00)$; Session 2 inserts $[10:30, 11:30)$ for same pro. | Session 2 raises `IntegrityError` with code `23P01`. |
| `test_slot_reservation_adjacent_slots_allowed` | Session 1 inserts $[10:00, 11:00)$; Session 2 inserts $[11:00, 12:00)$ for same pro. | Both transactions commit successfully (`201 Created`). |
| `test_slot_reservation_different_professionals_allowed`| Session 1 and Session 2 insert identical $[10:00, 11:00)$ for different pros. | Both transactions commit successfully (`201 Created`). |
| `test_slot_reservation_released_slot_reusable` | Session 1 inserts $[10:00, 11:00)$, then updates `status = 'released'`. Session 2 inserts $[10:00, 11:00)$. | Both transactions commit successfully. |
| `test_slot_reservation_expired_slot_reusable` | Session 1 inserts $[10:00, 11:00)$, then updates `status = 'expired'`. Session 2 inserts $[10:00, 11:00)$. | Both transactions commit successfully. |
| `test_slot_reservation_check_duration_constraint` | Insert reservation with `end_time <= start_time`. | Raises `CheckViolation` on `ck_slot_res_duration`. |
| `test_slot_reservation_check_status_constraint` | Insert reservation with invalid `status = 'bogus'`. | Raises `CheckViolation` on `ck_slot_res_status`. |

### 7.3 Forensic Audit Sign-Off Checklist
- [x] Schema compliance: Utilizes existing Phase 5 tables without modifying migrations.
- [x] Concurrency guarantee: Enforces `ex_slot_reservations_no_overlap` on `slot_reservations`.
- [x] Error mapping: Translates PostgreSQL error `23P01` to RFC 7807 HTTP 409 Conflict.
- [x] 15-minute hold TTL: Dual-tier background sweeper and lazy reaping fully specified.
- [x] Zero TODOs: All sections, algorithms, and SQL statements fully articulated.
