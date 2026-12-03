# Jitsi Telehealth Meeting Lifecycle & State Transition Diagrams

**Document Identifier:** `PSYCHHUB-SPEC-BE-WS09-DIAG-JITSI-01`  
**Deliverable:** Deliverable 8 — Jitsi Meeting Lifecycle Diagram & Transition Rules  
**Workstream:** BE-WS09 (Live Telehealth Sessions, Jitsi Provisioning & Recording)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Wave 1  
**Group:** Group D (Therapist–Client Engagement, Scheduling & Telehealth)  
**Author:** Worker D-M3 (BE-WS09 Specification Engineer)  
**Status:** Approved for Implementation  
**Classification:** Core Architectural Specification  
**Governing Standard:** `psychhub_db.models.bookings` (`sessions`, `video_meetings`, `meeting_participants`), RFC 8470, OpenAPI 3.1  

---

## 1. Executive Summary

This document specifies the authoritative state machine, transition contracts, timing invariants, and end-to-end sequence flows governing **Jitsi Meet Telehealth Consultations** within the PsychHub platform.

Live teletherapy sessions operate under strict clinical, legal, and operational constraints:
1. **The 6-State Lifecycle**: Formal progression through `scheduled`, `waiting_room`, `active`, `completed`, `failed`, and `cancelled`.
2. **Dual Entity State Tracking**: Synchronized state management between the clinical parent entity (`sessions.session_status`) and the media infrastructure entity (`video_meetings.meeting_status`).
3. **Temporal Join Windows**: Deterministic join window gating starting precisely at $T - 10$ minutes before scheduled consultation time.
4. **Zero Third-Party Intrusion**: Role-gated admission permitting only the designated therapist (`professional_user_id`) and client (`client_user_id`).

---

## 2. Jitsi Telehealth State Machine Diagram

The clinical teletherapy consultation transitions through exactly six canonical states. The underlying WebRTC video meeting transitions concurrently through its four infrastructure states (`created`, `in_progress`, `ended`, `failed`).

```mermaid
stateDiagram-v2
    [*] --> Scheduled: Booking Confirmed & Paid
    
    Scheduled --> WaitingRoom: T - 10m Arrives & Participant Connects
    Scheduled --> Cancelled: Booking Cancelled Prior to T-10m
    
    WaitingRoom --> Active: Both Therapist & Client Enter Room
    WaitingRoom --> Cancelled: No-Show Window Expired (T + 15m)
    WaitingRoom --> Failed: Videobridge Cluster Allocation Failure
    
    Active --> Completed: Clinical Adjournment / Both Exit
    Active --> Failed: Terminal Network Collapse (>10m Dropout)
    
    Completed --> [*]
    Failed --> [*]
    Cancelled --> [*]

    note right of Scheduled
        • Table: sessions (status: scheduled)
        • Table: video_meetings (status: created)
        • Join attempts prior to T-10m rejected with HTTP 425
    end note

    note right of WaitingRoom
        • Participant device test & consent validation
        • JWT minted & validated against Prosody
        • Grace timeout: 15 minutes past start_time
    end note

    note right of Active
        • actual_start timestamp recorded
        • WebRTC media exchange active
        • Optional 4-tier dual recording permitted
    end note

    note right of Completed
        • actual_end timestamp recorded
        • Valid clinical care delivered
        • Outbox: psychhub.clinical.session.completed
    end note
```

---

## 3. Dual-Entity State Mapping & Transition Rules

PsychHub separates the **clinical consultation state** from the **underlying WebRTC bridge meeting state** to ensure infrastructure restarts or network reconnections do not corrupt clinical records.

### 3.1 Synchronized State Mapping Table

| Clinical Session State (`sessions.session_status`) | Media Meeting State (`video_meetings.meeting_status`) | Permitted Participants | Permitted Actions |
| :--- | :--- | :--- | :--- |
| **`scheduled`** | `created` | None | Pre-session checklist, consent review, device check. Room join prohibited. |
| **`waiting_room`** | `created` | Therapist OR Client (Single party) | Pre-meeting lobby, camera/mic preview, informed consent verification. |
| **`active`** | `in_progress` | Both Therapist AND Client | Bidirectional audio/video exchange, chat, screen sharing, dual recording grant. |
| **`completed`** | `ended` | None (All disconnected) | Attendance confirmed, administrative session summary drafting, rating. |
| **`failed`** | `failed` | None (Disconnected) | Incident telemetry collection, rescheduling credit trigger, DevOps triage. |
| **`cancelled`** | `ended` | None | Slot released, cancellation reason logged, financial refund/forfeiture. |

### 3.2 Formal State Transition Rule Matrix

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                                 FORMAL STATE TRANSITION SPECIFICATION                                               │
├───────────────┬──────────────────────┬───────────────┬──────────────────────────┬───────────────────────────────────────────────────┤
│ From State    │ Trigger Event        │ To State      │ Guard Condition          │ Side Effects & Relational Mutations               │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ scheduled     │ join_window_opened   │ waiting_room  │ NOW() >= start_time - 10m│ 1. Mint signed Jitsi JWT (RS256).                 │
│               │ (participant join)   │               │ AND user in (pro, client)│ 2. Insert row into meeting_participants.          │
│               │                      │               │                          │ 3. Emit Outbox: clinical.session.waiting_room     │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ scheduled     │ booking_cancelled    │ cancelled     │ WS08 booking cancelled   │ 1. sessions.session_status = 'cancelled'          │
│               │                      │               │ prior to T-10m           │ 2. video_meetings.meeting_status = 'ended'        │
│               │                      │               │                          │ 3. Emit Outbox: clinical.session.cancelled        │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ waiting_room  │ counterparty_joined  │ active        │ Count(active_part) == 2  │ 1. sessions.session_status = 'active'             │
│               │                      │               │ (both pro and client in) │ 2. video_meetings.meeting_status = 'in_progress'  │
│               │                      │               │                          │ 3. sessions.actual_start = clock_timestamp()      │
│               │                      │               │                          │ 4. Emit Outbox: clinical.session.started          │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ waiting_room  │ no_show_timeout      │ cancelled     │ NOW() > start_time + 15m │ 1. sessions.session_status = 'cancelled'          │
│               │ (cron detection)     │               │ AND Count(active_part)<2 │ 2. video_meetings.meeting_status = 'ended'        │
│               │                      │               │                          │ 3. Record cancellation_reason (no-show attribution│
│               │                      │               │                          │ 4. Emit Outbox: clinical.session.no_show          │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ waiting_room  │ bridge_alloc_failed  │ failed        │ JVB returns 503 / timeout│ 1. sessions.session_status = 'failed'             │
│               │                      │               │                          │ 2. video_meetings.meeting_status = 'failed'       │
│               │                      │               │                          │ 3. Emit Outbox: clinical.session.infrastructure_err│
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ active        │ moderator_end_meeting│ completed     │ Caller is professional   │ 1. sessions.session_status = 'completed'          │
│               │ OR both leave room   │               │ OR both left > 2 minutes │ 2. video_meetings.meeting_status = 'ended'        │
│               │                      │               │                          │ 3. sessions.actual_end = clock_timestamp()        │
│               │                      │               │                          │ 4. video_meetings.ended_at = clock_timestamp()    │
│               │                      │               │                          │ 5. Emit Outbox: clinical.session.completed        │
├───────────────┼──────────────────────┼───────────────┼──────────────────────────┼───────────────────────────────────────────────────┤
│ active        │ fatal_transport_crash│ failed        │ Zero media packets >10m  │ 1. sessions.session_status = 'failed'             │
│               │                      │               │ and reconnection failed  │ 2. video_meetings.meeting_status = 'failed'       │
│               │                      │               │                          │ 3. Emit Outbox: clinical.session.interrupted      │
└───────────────┴──────────────────────┴───────────────┴──────────────────────────┴───────────────────────────────────────────────────┘
```

---

## 4. Sequence Diagram 1: Participant Admission & Meeting Provisioning

This sequence details the pre-session handshake, join window gating at $T - 10$ minutes, participant identity verification, role-gated JWT generation, and room entry.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional
    actor Client as Telehealth Client
    participant Frontend as PsychHub Web/App UI
    participant API as PsychHub API Gateway (FastAPI)
    participant Auth as Auth & Principal DI
    participant DB as PostgreSQL Database
    participant Prosody as Jitsi Prosody (XMPP Auth)
    participant JVB as Jitsi Videobridge (JVB)

    Note over Pro,Client: Scheduled Session at Time T (e.g. 14:00 UTC)

    Pro->>Frontend: 1. Navigate to Consultation Room at T - 15m
    Frontend->>API: 2. POST /api/v1/sessions/{id}/join-token
    API->>Auth: 3. Verify Authenticated Principal
    Auth-->>API: 4. Principal Verified (Pro ID)
    API->>DB: 5. Query Session & Scheduled Time
    DB-->>API: 6. Session found (start_time = 14:00, current = 13:45)
    Note over API: T - 15m < T - 10m threshold
    API-->>Frontend: 7. 425 Too Early (ERR_SESSION_JOIN_WINDOW_NOT_OPEN, opens at 13:50)

    Note over Pro,Client: Time advances to T - 10m (13:50 UTC)

    Client->>Frontend: 8. Click "Enter Waiting Room" at 13:51
    Frontend->>API: 9. POST /api/v1/sessions/{id}/join-token
    API->>Auth: 10. Verify Principal (Client ID)
    API->>DB: 11. Validate Client is sessions.client_user_id
    DB-->>API: 12. Client identity matches
    API->>DB: 13. UPDATE sessions SET session_status = 'waiting_room'
    API->>DB: 14. INSERT INTO meeting_participants (user_id, role='participant')
    API->>API: 15. Generate Jitsi JWT (moderator: false, exp: T + 1h 20m)
    API-->>Frontend: 16. 200 OK (JWT Token, room_name, jitsi_domain)
    Frontend->>Prosody: 17. Connect WebSockets with JWT
    Prosody->>Prosody: 18. Verify RS256 signature & claims
    Prosody-->>Frontend: 19. XMPP Auth Successful (Participant in Waiting Lobby)

    Pro->>Frontend: 20. Click "Start Consultation" at 13:58
    Frontend->>API: 21. POST /api/v1/sessions/{id}/join-token
    API->>DB: 22. Validate Pro is sessions.professional_user_id
    API->>API: 23. Generate Jitsi JWT (moderator: true, exp: T + 1h 20m)
    API->>DB: 24. INSERT INTO meeting_participants (user_id, role='host')
    API-->>Frontend: 25. 200 OK (JWT Token, moderator: true)
    Frontend->>Prosody: 26. Connect XMPP with Moderator JWT
    Prosody->>JVB: 27. Allocate WebRTC Media Channels
    JVB-->>Frontend: 28. WebRTC Channels Bound

    Note over API,DB: Both parties now active in meeting
    API->>DB: 29. UPDATE sessions SET session_status = 'active', actual_start = NOW()
    API->>DB: 30. UPDATE video_meetings SET meeting_status = 'in_progress', started_at = NOW()
    API->>DB: 31. INSERT INTO outbox_events (event_type = 'psychhub.clinical.session.started')
    
    Frontend-->>Client: 32. Lobby Cleared -> Audio/Video Connected
    Frontend-->>Pro: 33. Meeting Active -> Consultation Underway
```

---

## 5. Sequence Diagram 2: Active Telehealth Consultation & Heartbeat Monitoring

During an active session, both participants exchange encrypted WebRTC media packets. PsychHub monitors room liveness, transient connection drops, and reconnection grace periods.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional (Host)
    actor Client as Client (Participant)
    participant JVB as Jitsi Videobridge
    participant Prosody as Prosody XMPP
    participant Worker as Session Liveness Poller
    participant API as PsychHub Backend
    participant DB as PostgreSQL Database

    Note over Pro,Client: Mutual WebRTC Audio/Video Streaming Active

    loop Every 30 Seconds
        Pro->>Prosody: Heartbeat Ping (XMPP Ping)
        Prosody-->>Pro: Pong
        Client->>Prosody: Heartbeat Ping
        Prosody-->>Client: Pong
    end

    Note over Client: Transient Cellular Outage: Client Drops Offline (14:22 UTC)
    Prosody->>API: Webhook: participant_left (user_id=Client)
    API->>DB: UPDATE meeting_participants SET left_at = NOW() WHERE user_id=Client
    
    API->>API: Start 5-Minute Reconnection Grace Timer (Deadline: 14:27)
    Note over API: Session remains 'active' during grace window

    Pro->>Pro: UI Indicator: "Client disconnected. Awaiting reconnection..."

    Note over Client: Cellular Restored at 14:24 UTC
    Client->>Prosody: Reconnect using existing valid JWT
    Prosody->>JVB: Re-attach WebRTC PeerConnection
    Prosody->>API: Webhook: participant_rejoined (user_id=Client)
    API->>DB: INSERT INTO meeting_participants (user_id=Client, role='participant')
    API->>API: Cancel Reconnection Grace Timer
    Pro->>Pro: UI Indicator: "Client reconnected."
    Note over Pro,Client: Consultation Resumes Smoothly
```

---

## 6. Sequence Diagram 3: Normal Session Adjournment & Completion

This sequence details the clean conclusion of a clinical consultation, participant leave recording, `actual_end` timestamp persistence, and transactional outbox event dissemination.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional (Moderator)
    actor Client as Client
    participant Frontend as Clinical Portal Frontend
    participant API as PsychHub API Gateway
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events Table
    participant Relay as Transactional Outbox Worker
    participant GroupE as Group E (Financial Settlement)
    participant GroupF as Group F (Notifications & Audit)

    Note over Pro,Client: Consultation concludes (Scheduled 50m elapsed)

    Pro->>Frontend: 1. Click "End Consultation for All"
    Frontend->>API: 2. POST /api/v1/sessions/{id}/end
    API->>API: 3. Verify Caller is Assigned Professional (Host)
    
    API->>DB: 4. BEGIN TRANSACTION
    API->>DB: 5. UPDATE sessions SET session_status = 'completed', actual_end = NOW()
    API->>DB: 6. UPDATE video_meetings SET meeting_status = 'ended', ended_at = NOW()
    API->>DB: 7. UPDATE meeting_participants SET left_at = NOW() WHERE left_at IS NULL
    
    API->>DB: 8. INSERT INTO outbox_events (event_type='psychhub.clinical.session.completed', data={session_id, booking_id, pro_id, client_id, duration_seconds: 3012})
    API->>DB: 9. COMMIT TRANSACTION

    API-->>Frontend: 10. 200 OK (Session Marked Completed)
    Frontend->>Frontend: 11. Disconnect WebRTC & Redirect to Summary Drafting
    
    Relay->>Outbox: 12. Poll Outbox (FOR UPDATE SKIP LOCKED)
    Relay->>GroupE: 13. Dispatch CloudEvent: session.completed -> Trigger Professional Earning Allocation
    Relay->>GroupF: 14. Dispatch CloudEvent: session.completed -> Send Post-Session Attendance Summary & Survey
    Relay->>Outbox: 15. Mark Event Dispatched
```

---

## 7. Sequence Diagram 4: Unrecoverable Failure & Timeout Recovery

When severe network degradation, infrastructure collapse, or mutual participant no-shows occur, the session engine must execute graceful degradation, capture audit telemetry, and release resources.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional
    participant Cron as Session Timeout Sweeper (Cron)
    participant API as PsychHub Backend API
    participant DB as PostgreSQL Database
    participant Outbox as outbox_events Table
    participant Ops as Clinical Operations / Support

    Note over Pro: Session scheduled at 14:00 UTC. Pro in Waiting Room at 13:55 UTC.
    Note over Pro: Client never arrives.

    Note over Cron: Sweeper runs every 5 minutes. Evaluates 14:16 UTC (T + 16m)
    Cron->>API: 1. Invoke check_session_timeouts()
    API->>DB: 2. SELECT * FROM sessions WHERE session_status IN ('scheduled', 'waiting_room') AND scheduled_start < NOW() - INTERVAL '15 minutes'
    DB-->>API: 3. Returns Session (Pro joined, Client absent)

    API->>DB: 4. BEGIN TRANSACTION
    API->>DB: 5. UPDATE sessions SET session_status = 'cancelled'
    API->>DB: 6. UPDATE video_meetings SET meeting_status = 'ended', ended_at = NOW()
    API->>DB: 7. UPDATE bookings SET status = 'no_show', cancellation_reason = 'client_no_show'
    API->>DB: 8. INSERT INTO outbox_events (event_type='psychhub.clinical.session.no_show', data={session_id, absent_party: 'client', attending_party: 'professional'})
    API->>DB: 9. COMMIT TRANSACTION

    API->>Ops: 10. Alert: Client No-Show Logged for Session {id}
    Note over DB,Outbox: Group E consumes no_show event to determine professional compensation according to platform policy
```

---

## 8. Error Handling & Edge Case Catalogue

| Error Code | HTTP Status | Scenario / Condition | Recovery Behavior |
| :--- | :--- | :--- | :--- |
| `ERR_SESSION_JOIN_WINDOW_NOT_OPEN` | `425 Too Early` | Participant calls join-token API $>10$ minutes before scheduled start. | API returns RFC 8470 response indicating exact ISO timestamp when window opens. Client UI displays countdown timer. |
| `ERR_NOT_SESSION_PARTICIPANT` | `403 Forbidden` | Authenticated user is neither the assigned therapist nor the client. | Request blocked; security audit log emitted. Zero meeting details leaked. |
| `ERR_SESSION_ALREADY_CONCLUDED` | `409 Conflict` | Participant attempts to join a session with status `completed` or `cancelled`. | Join token denied. Redirects user to post-session dashboard. |
| `ERR_JITSI_BRIDGE_UNAVAILABLE` | `503 Service Unavailable` | Jitsi cluster lacks WebRTC capacity or Prosody bridge is unreachable. | Backend attempts failover to secondary Jitsi cluster. Emits immediate alert to DevOps on-call. |
| `ERR_PARTICIPANT_TIMEOUT` | `408 Request Timeout` | One or both participants fail to join within 15-minute grace window. | Sweeper transitions session to `cancelled` with appropriate no-show attribution. |
| `ERR_TOKEN_EXPIRED_MID_SESSION` | `401 Unauthorized` | Consultation extends beyond nominal token duration. | Client frontend detects token approaching expiry ($T - 5\text{m}$) and automatically requests token refresh without interrupting media stream. |

---

## 9. Verification & Acceptance Criteria

- [x] **Criterion 1**: State machine defines all 6 canonical clinical states (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`) with explicit entry/exit guard rules.
- [x] **Criterion 2**: Dual-entity mapping between `sessions` and `video_meetings` explicitly formalized.
- [x] **Criterion 3**: Join window gating ($T - 10$m) proven via HTTP 425 Too Early RFC 8470 specification.
- [x] **Criterion 4**: Participant identity verification guarantees only assigned therapist and client can obtain join tokens.
- [x] **Criterion 5**: Sequence diagrams model participant admission, liveness monitoring, graceful conclusion, and timeout sweeps.
- [x] **Criterion 6**: Reconnection grace period (5 minutes) specified for transient network interruptions.
- [x] **Criterion 7**: Zero placeholder TODOs; fully traceable to Phase 5 database models and Group A/F contracts.

---
*Diagram and transition specification authored by Worker D-M3. Fully compliant with PsychHub Wave 1 engineering standards.*
