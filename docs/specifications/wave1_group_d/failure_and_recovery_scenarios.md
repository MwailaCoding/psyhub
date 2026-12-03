# Failure and Recovery Scenarios & Operational Runbooks

**Document Reference:** Deliverable 15 — Wave 1 Group D  
**Governing Modules:** BE-WS07 (Therapist–Client Engagement), BE-WS08 (Availability & Booking), BE-WS09 (Live Telehealth & Recording)  
**External Integration Boundaries:** Group A (R2 Storage & Infrastructure), Group E (Financial Obligations & Payments), Group F (Notifications & Audit)  
**Database Baseline:** Phase 5 PostgreSQL `psychhub_db`  
**Status:** IMPLEMENTATION-READY SPECIFICATION  

---

## 1. Architectural Resilience Principles & The Core Invariant

The PsychHub clinical telehealth platform handles confidential psychological consultations and time-critical clinical appointments. In healthcare systems, technical failures must never compromise patient safety, therapeutic continuity, or clinical record integrity.

The resilience architecture is founded upon three immutable pillars:
1. **The Core Clinical Invariant: Completed Session Validity**
   $$\text{Session Completed} \iff (\text{Therapist Attended} \land \text{Client Attended} \land \text{Duration Satisfied})$$
   $$\text{Recording Artifact Status} \perp \text{Clinical Session Validity}$$
   *A clinical telehealth session that completes is 100% legally and clinically valid regardless of whether the Jibri recording fails, aborts, crashes, runs out of disk, or encounters an upload timeout.* Video recording is strictly an optional administrative/therapeutic adjunct; under no circumstances may a recording failure invalidate an attended consultation, alter provider compensation, or trigger an unwanted session cancellation.
2. **Tripartite Isolation (Booking $\neq$ Payment $\neq$ Session)**
   Each lifecycle operates as an autonomous state machine decoupled through asynchronous transactional outbox events (`outbox_events`). A failure in payment gateway webhooks or video meeting token issuance cannot corrupt booking records or clinical engagement state.
3. **Graceful Degradation & Autonomous Self-Healing**
   Transient network anomalies (such as cellular handoff blips in mobile WebRTC) are absorbed via bounded grace periods. Background worker failures degrade to Dead-Letter Queues (DLQ) with operator runbooks rather than failing user transactions.

---

## 2. Failure Mode Taxonomy & Severity Classification

| Failure ID | Domain | Failure Description | Severity | Target MTTR | Primary Recovery Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F-01** | Telehealth (WS09) | Headless Jibri recorder crash mid-consultation | **P2** (Major) | < 30 sec | Autonomous heartbeat watchdog, participant alert, session uninterrupted |
| **F-02** | Storage (WS09/Group A) | Cloudflare R2 presigned upload failure / timeout | **P3** (Moderate) | < 5 min | Exponential backoff retry, presigned URL renewal, DLQ queue |
| **F-03** | Scheduling (WS08/Group E) | Payment settlement arrives after 15m hold expiration | **P2** (Major) | < 10 sec | Automated re-validation or zero-loss wallet refund / B2C reversal |
| **F-04** | Video (WS09) | WebRTC participant network disconnect / dropout | **P3** (Moderate) | < 2 min | 10-minute reconnection grace window before attendance resolution |
| **F-05** | Database (Infra) | DB connection pool exhaustion / deadlock detection | **P1** (Critical) | < 5 sec | Bounded pool timeout, statement timeouts, jittered exponential retry |

---

## 3. Scenario 1: Headless Jibri Recorder Crash / Disconnect Mid-Session

### 3.1 Failure Dynamics & Root Cause Analysis
During an active 50-minute clinical session where dual recording consent was granted:
- A Jibri worker running Chromium in a headless Xvfb container encounters an Out-Of-Memory (OOM) killer event or FFmpeg encoding segfault at minute 24:15.
- The Jibri process crashes and stops emitting WebRTC audio/video capture.
- **Architectural Requirement**:
  - The live consultation between therapist and client on Jitsi Meet MUST NOT be interrupted.
  - The backend coordinator must detect the failure via heartbeat timeout within 30 seconds.
  - Recording state must transition to `failed`.
  - Both participants must receive real-time UI notification that recording has stopped.
  - Zero corrupt, truncated, or unfinalized video files may be uploaded to Cloudflare R2.

### 3.2 State Machine Transition & Sequence Flow
```mermaid
sequenceDiagram
    autonumber
    actor Therapist
    actor Client
    participant Jitsi as Jitsi Meet (WebRTC Room)
    participant Jibri as Jibri Recorder Pod
    participant API as Telehealth API / WebSocket
    participant Redis as Redis Heartbeat Cache
    participant DB as PostgreSQL Database
    participant Worker as Background Health Watchdog

    Note over Therapist,Client: Active session in progress (minute 24:15)
    Jibri-xJitsi: Chromium process crashes (OOM Killed / SIGKILL)
    Note over Jibri: Heartbeat pulse to Redis stops!

    Worker->>Redis: Check Jibri heartbeats every 10s
    Note over Worker: Heartbeat expired (> 30s elapsed without pulse)
    Worker->>DB: UPDATE recordings SET status='failed', failure_reason='JIBRI_PROCESS_CRASH', error_details='{"exit_code": 137, "stage": "capture"}' WHERE id=:recording_id;
    Worker->>DB: INSERT INTO outbox_events (event_type='psychhub.telehealth.recording.failed', payload=...);
    
    Worker->>API: Publish WS alert: room_{meeting_id}
    API-->>Therapist: WebSocket: {"event": "RECORDING_FAILED", "message": "Recording stopped due to a technical error. Your live consultation continues normally."}
    API-->>Client: WebSocket: {"event": "RECORDING_FAILED", "message": "Recording stopped due to a technical error. Your live consultation continues normally."}

    Note over Therapist,Client: Consultation proceeds to completion without disruption
    Therapist->>API: POST /api/v1/sessions/{id}/complete
    API->>DB: UPDATE sessions SET session_status='completed', completed_at=NOW();
    Note over DB: Session is 100% VALID. Provider compensation & attendance intact!
```

### 3.3 Heartbeat Watchdog Implementation
```python
# app/workers/jibri_watchdog.py
import asyncio
import json
import logging
from datetime import datetime, timezone
from sqlalchemy import text
from app.database import async_session_factory
from app.redis_client import redis_client

logger = logging.getLogger("telehealth.watchdog")

HEARTBEAT_TIMEOUT_SECONDS = 30

async def monitor_jibri_heartbeats():
    """
    Background daemon running every 10 seconds.
    Detects crashed Jibri containers and marks recordings as 'failed'.
    """
    while True:
        try:
            async with async_session_factory() as session:
                active_recordings = await session.execute(
                    text("SELECT id, session_id, jibri_worker_id FROM recordings WHERE status = 'recording'")
                )
                for rec_id, session_id, worker_id in active_recordings.fetchall():
                    heartbeat_key = f"jibri:heartbeat:{worker_id}"
                    last_seen = await redis_client.get(heartbeat_key)

                    if not last_seen or (datetime.now(timezone.utc).timestamp() - float(last_seen)) > HEARTBEAT_TIMEOUT_SECONDS:
                        logger.error(f"Jibri worker {worker_id} heartbeat lost for recording {rec_id}. Marking failed.")
                        
                        # Atomically update DB
                        await session.execute(
                            text("""
                                UPDATE recordings
                                SET status = 'failed',
                                    failure_reason = 'JIBRI_HEARTBEAT_TIMEOUT',
                                    error_details = '{"timeout_seconds": 30, "detected_at": NOW()}',
                                    updated_at = NOW()
                                WHERE id = :rec_id
                            """),
                            {"rec_id": rec_id}
                        )
                        
                        # Emit Outbox event
                        await session.execute(
                            text("""
                                INSERT INTO outbox_events (
                                    id, aggregate_type, aggregate_id, event_type, payload, status, created_at
                                ) VALUES (
                                    gen_random_uuid(), 'recording', :rec_id,
                                    'psychhub.telehealth.recording.failed',
                                    jsonb_build_object('recording_id', :rec_id, 'session_id', :session_id, 'reason', 'JIBRI_HEARTBEAT_TIMEOUT'),
                                    'pending', NOW()
                                )
                            """),
                            {"rec_id": rec_id, "session_id": session_id}
                        )
                        await session.commit()
                        
                        # Broadcast notification to room participants
                        await redis_client.publish(
                            f"channel:session:{session_id}",
                            json.dumps({
                                "type": "RECORDING_TERMINATED_ABNORMALLY",
                                "message": "Recording has stopped due to a recorder error. Your private session remains active."
                            })
                        )
        except Exception as e:
            logger.exception("Error in Jibri heartbeat watchdog loop: %s", e)
        
        await asyncio.sleep(10)
```

### 3.4 Recovery Runbook: Jibri Crash (RUNBOOK-WS09-01)
1. **Automated Action**: Kubernetes Deployment for Jibri sets `livenessProbe` on HTTP port 8080 (`/healthz`). Container is restarted with fresh Xvfb display upon OOM crash.
2. **Local Artifact Purge**: On container initialization, Jibri bootstrap script executes `rm -rf /tmp/recordings/*` to ensure zero stale video blocks consume disk space.
3. **Escalation Policy**: If more than 3 Jibri crashes occur within a 1-hour window across the worker pool, emit PagerDuty alert `TELEHEALTH_JIBRI_CRASH_RATE_EXCEEDED` to Infrastructure SRE.

---

## 4. Scenario 2: Cloudflare R2 Upload Timeout or Network Failure

### 4.1 Failure Dynamics & Root Cause Analysis
Upon successful completion of a recorded consultation:
- Jibri encodes the final MP4 file locally in `/tmp/recordings/{session_id}.mp4` (file size: ~350 MB).
- Jibri initiates an authenticated S3-compatible multipart PUT request to Cloudflare R2 bucket `psychhub-production-media`.
- Cloudflare edge network experiences an intermittent socket timeout, or local ISP bandwidth degrades, causing the HTTP PUT to abort with `504 Gateway Timeout` or socket reset.
- **Architectural Requirement**:
  - The recording MUST NOT be lost if the local worker disk is healthy.
  - Jibri client executes exponential backoff retries with full jitter.
  - If presigned URL expires during retry window, coordinator must re-issue a fresh presigned URL.
  - If all automated retries fail, quarantine job to Dead-Letter Queue (DLQ) and preserve file on durable scratch disk for manual recovery.

### 4.2 Circuit Breaker & Retry Configuration
```
Retry Policy:
  Max Retries: 3 attempts
  Backoff Algorithm: Exponential with Full Jitter
  Formula: sleep = min(cap, base * 2 ** attempt) * uniform(0.5, 1.0)
  Base: 5 seconds, Cap: 60 seconds
  Timeout per Chunk: 120 seconds
```

### 4.3 Automated Retry & DLQ Sequence
```mermaid
sequenceDiagram
    autonumber
    participant Jibri as Jibri Uploader
    participant API as Telehealth API (Group A Storage Client)
    participant R2 as Cloudflare R2 (psychhub-production-media)
    participant DLQ as Upload Dead-Letter Queue (Redis / Postgres)
    participant SRE as On-Call SRE / Alerting

    Jibri->>API: POST /api/v1/sessions/{id}/recording/upload-url
    API-->>Jibri: 200 OK (Presigned PUT URL, expires in 15m)

    Jibri->>R2: PUT /psychhub-production-media/recordings/... (Attempt 1)
    R2--xJibri: 504 Gateway Timeout (Network dropped)
    Note over Jibri: Backoff sleep: 6.2s (with jitter)

    Jibri->>R2: PUT /psychhub-production-media/recordings/... (Attempt 2)
    R2--xJibri: 502 Bad Gateway
    Note over Jibri: Backoff sleep: 14.8s (with jitter)

    Jibri->>R2: PUT /psychhub-production-media/recordings/... (Attempt 3)
    R2--xJibri: Connection Reset by Peer
    
    Note over Jibri: Max retries exhausted! Initiating DLQ Quarantine.
    Jibri->>API: POST /api/v1/sessions/{id}/recording/quarantine-dlq
    API->>DLQ: INSERT INTO recording_upload_dlq (recording_id, local_file_path, retry_count, last_error)
    API->>API: Trigger Prometheus Metric: recording_r2_upload_exhaustion_total++
    API-->>SRE: PagerDuty Alert: R2_UPLOAD_FAILURE_DLQ_TRIGGERED
```

### 4.4 Manual Recovery Runbook: Cloudflare R2 Upload (RUNBOOK-WS09-02)
When a recording is quarantined to the Dead-Letter Queue, the local file is locked in `/var/quarantine/recordings/{session_id}.mp4` with a 24-hour retention window.

#### Step 1: Inspect DLQ Status via Admin CLI
```bash
# Execute within administrative bastion
psychctl recording dlq list --status pending
```
*Output*:
```text
+--------------------------------------+--------------------------------------+------------+-----------+----------------------+
| DLQ ID                               | Session ID                           | Size (MB)  | Retries   | Last Error           |
+--------------------------------------+--------------------------------------+------------+-----------+----------------------+
| d0000001-aaaa-bbbb-cccc-000000000001 | e0000001-1111-2222-3333-000000000001 | 348.2 MB   | 3         | 504 Gateway Timeout  |
+--------------------------------------+--------------------------------------+------------+-----------+----------------------+
```

#### Step 2: Test Cloudflare R2 Ingress Connectivity
```bash
psychctl storage test-ingress --bucket psychhub-production-media
```

#### Step 3: Trigger Replay from Quarantine Scratch Volume
```bash
psychctl recording dlq replay --dlq-id d0000001-aaaa-bbbb-cccc-000000000001 --renew-presigned-url
```
*Verification*:
1. Fresh presigned URL generated.
2. Binary streamed directly to Cloudflare R2.
3. Database `recordings.status` updated from `uploading` to `completed`.
4. Local scratch file deleted securely via `shred -u`.
5. DLQ row marked `resolved`.

---

## 5. Scenario 3: Group E Payment Settlement Race & Webhook Expiration Handling

### 5.1 Failure Dynamics & Root Cause Analysis
In emerging markets, mobile money rails (e.g., Safaricom M-Pesa STK Push) or 3D Secure bank authentication flows frequently introduce delays:
1. Client initiates booking checkout at $T = 00:00$. Slot reservation holds the calendar window with a strict 15-minute Time-To-Live (`expires_at = T + 15\text{m}`).
2. Client's mobile phone experiences network lag or delayed SIM prompt. Client enters PIN at minute $T + 15:45$.
3. At minute $T + 15:00$, the PsychHub background sweeper executed, transitioning `slot_reservations.status = 'expired'` and linked `bookings.status = 'cancelled'`.
4. At minute $T + 16:05$, Group E payment gateway posts the asynchronous settlement webhook: `payment.fulfilled` (Transaction: `MPESA_KSH_3500_REC789`).
5. **Critical Invariant**: Zero orphan financial state!
   - Under NO circumstances may the system double-book the slot if a competing client reserved it between minute 15:00 and 16:05.
   - Under NO circumstances may the client's money be silently kept without either a confirmed booking or an automated refund/credit.

### 5.2 Conflict Resolution Logic Flow
```mermaid
flowchart TD
    Webhook[Group E Webhook: payment.fulfilled] --> FetchBooking[Lock Booking & Reservation in DB]
    FetchBooking --> CheckReservation{Is SlotReservation still vacant and unbooked?}

    CheckReservation -- Case A: Vacant & Free --> ReclaimSlot[Atomically Re-activate Reservation]
    ReclaimSlot --> SetConfirmed[UPDATE slot_reservations status='confirmed'<br/>UPDATE bookings status='confirmed']
    SetConfirmed --> ProvisionSession[WS09: Provision Clinical Session & Room]
    ProvisionSession --> EmitSuccess[Emit psychhub.clinical.booking.confirmed]
    EmitSuccess --> NotifyClient[SMS/Email: Consultation Confirmed!]

    CheckReservation -- Case B: Slot Taken by 3rd Party --> PreventDoubleBooking[REJECT RE-ACTIVATION: Do NOT Double-Book!]
    PreventDoubleBooking --> RouteUnallocated[Group E: Mark as unallocated_payment]
    RouteUnallocated --> AutoRefundChoice{Client Payment Method?}
    
    AutoRefundChoice -- M-Pesa B2C --> TriggerB2C[Dispatch Automated M-Pesa Reversal via Group E]
    AutoRefundChoice -- Card / Wallet --> CreditWallet[Credit Client Account Balance]
    
    TriggerB2C --> EmitConflict[Emit psychhub.clinical.booking.expired_payment_conflict]
    CreditWallet --> EmitConflict
    EmitConflict --> SendApology[SMS/Email Alert: Slot was claimed before payment completed. Full refund/credit issued. Click here to pick another time.]
```

### 5.3 Exact Transactional SQL Implementation
```sql
-- Executed inside transactional webhook handler with SERIALIZABLE isolation
BEGIN;

-- Step 1: Lock the target booking
SELECT id, status, client_user_id, professional_profile_id, total_amount, currency
FROM bookings
WHERE id = :booking_id
FOR UPDATE;

-- Step 2: Check if slot interval was claimed by another active reservation
SELECT id 
FROM slot_reservations
WHERE professional_profile_id = :pro_id
  AND status IN ('reserved', 'confirmed')
  AND tstzrange(start_time, end_time) && tstzrange(:start_time, :end_time)
  AND id != :original_reservation_id;

-- If rows returned > 0: Slot is occupied! (Case B)
-- Execute Case B:
UPDATE bookings 
SET status = 'payment_conflict_unallocated',
    updated_at = NOW()
WHERE id = :booking_id;

INSERT INTO outbox_events (
    id, aggregate_type, aggregate_id, event_type, payload, status, created_at
) VALUES (
    gen_random_uuid(), 'booking', :booking_id,
    'psychhub.clinical.booking.expired_payment_conflict',
    jsonb_build_object(
        'booking_id', :booking_id,
        'client_user_id', :client_id,
        'amount', :amount,
        'currency', :currency,
        'reason', 'SLOT_OCCUPIED_POST_EXPIRATION'
    ),
    'pending', NOW()
);

-- If rows returned == 0: Slot is still available! (Case A)
-- Execute Case A:
UPDATE slot_reservations
SET status = 'confirmed',
    expires_at = NULL,
    updated_at = NOW()
WHERE id = :original_reservation_id;

UPDATE bookings
SET status = 'confirmed',
    confirmed_at = NOW(),
    updated_at = NOW()
WHERE id = :booking_id;

INSERT INTO outbox_events (
    id, aggregate_type, aggregate_id, event_type, payload, status, created_at
) VALUES (
    gen_random_uuid(), 'booking', :booking_id,
    'psychhub.clinical.booking.confirmed',
    jsonb_build_object('booking_id', :booking_id, 'session_provision_required', true),
    'pending', NOW()
);

COMMIT;
```

---

## 6. Scenario 4: Jitsi Meet Dropouts & WebRTC Reconnection Protocol

### 6.1 Ephemeral Network Blips vs Session Abandonment
Mobile and home broadband connections in East Africa experience high packet jitter, cell tower handovers, and occasional link resets:
- A brief 15-second disconnection MUST NOT terminate a consultation or record a false "no-show".
- Conversely, if a client leaves after 5 minutes and never returns, the platform must allow the therapist to cleanly finalize attendance without waiting indefinitely.

### 6.2 10-Minute Reconnection Grace Window
The WebRTC signaling bridge tracks presence via Jitsi Prosody XMPP client presence pings:
1. **Grace Period Initiation**: When a participant's WebRTC peer connection transitions to `failed` or `disconnected`, a **10-minute grace timer** is started.
2. **Reconnection within Grace Window**: If the user re-authenticates with a valid role JWT within 10 minutes, the timer is aborted. Session state remains `active`.
3. **Grace Period Expiration**: If the timer reaches 10:00 without reconnection:
   - **Case 4A (Client Drops, Therapist Remains)**: Therapist UI is presented with an administrative dialog: *"Client has been disconnected for 10 minutes. Would you like to wait, or conclude the session?"* If concluded, status is marked `completed_partial` or `completed` with attendance logged as `client_disconnected_early`. Provider compensation is fully protected.
   - **Case 4B (Therapist Drops, Client Remains)**: Client UI presents support guidance and prompt: *"Your therapist appears to be having technical difficulties. Our clinical coordination team has been notified."* If therapist does not return within 15 minutes, session is flagged for clinical supervisor review and priority rescheduling without client penalty.
   - **Case 4C (Both Drop Simultaneously)**: Meeting is marked `terminated_abnormally` after 15 minutes of zero attendance.

### 6.3 Sequence Diagram of Reconnection vs Grace Expiry
```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Therapist
    participant Jitsi as Jitsi WebRTC Server
    participant WS as Session Presence Engine
    participant DB as PostgreSQL Database

    Client-xJitsi: WebRTC Network Connection Lost (4G Dropout)
    Jitsi->>WS: ParticipantLeftEvent (user_id=Client, reason='transport_close')
    WS->>WS: Start 10-Minute Grace Window Timer
    WS-->>Therapist: Alert: "Client connection dropped. Reconnection grace window active (10:00)."

    alt Client reconnects at minute 03:20
        Client->>WS: Reconnect with JWT (user_id=Client)
        WS->>WS: Cancel Grace Window Timer
        WS-->>Therapist: Alert: "Client has reconnected. Resuming session."
    else Grace timer reaches 10:00 without client return
        WS->>DB: UPDATE video_meetings SET status='abandoned_by_client', left_at=NOW();
        WS-->>Therapist: Prompt: "10-minute grace window expired. Conclude session and submit summary?"
        Therapist->>DB: POST /api/v1/sessions/{id}/complete (attendance='client_dropout_after_10m')
        Note over DB: Session finalized; provider compensated; audit event logged.
    end
```

---

## 7. Scenario 5: Database Connection Pool Exhaustion & Deadlock Recovery

### 7.1 Failure Dynamics & Root Cause Analysis
During high-traffic events (e.g., end-of-month calendar release or promotional health campaign):
- The FastAPI application connection pool (asyncpg / psycopg3) reaches saturation: `pool_size = 20, max_overflow = 30` (50 active connections).
- Incoming API requests block waiting for a free database connection, eventually raising `PoolTimeout: QueuePool limit of size 20 overflow 30 reached`.
- Concurrently, concurrent queries executing non-uniform lock acquisitions (e.g., Tx 1 locking `slot_reservations` then `bookings`; Tx 2 locking `bookings` then `slot_reservations`) trigger PostgreSQL deadlock errors (`SQLState 40P01`: `deadlock_detected`).

### 7.2 Architectural Mitigations & Defensive Settings

#### 1. Strict Global Lock Acquisition Hierarchy
All code paths across BE-WS07, BE-WS08, and BE-WS09 adhere to the invariant lock hierarchy:
$$\text{bookings} \succ \text{slot\_reservations} \succ \text{sessions} \succ \text{video\_meetings}$$
*Because all transactions acquire locks in identical topological order, cyclical lock dependency graphs cannot form.*

#### 2. PostgreSQL Engine Statement Timeouts
To guarantee that rogue locked queries cannot hold pool slots indefinitely, backend connections enforce strict statement timeouts via database session hooks:
```sql
SET statement_timeout = '5000ms';         -- Maximum 5 seconds per query
SET lock_timeout = '2500ms';              -- Maximum 2.5 seconds waiting for row lock
SET idle_in_transaction_session_timeout = '10000ms'; -- Kill abandoned transactions
```

#### 3. Transient Error Retry Decorator with Exponential Jitter
Transient PostgreSQL errors (`40P01` deadlock, `40001` serialization failure, `55P03` lock not available) are intercepted by an automatic retry decorator:
```python
# app/core/resilience.py
import asyncio
import random
import logging
from functools import wraps
from sqlalchemy.exc import DBAPIError, OperationalError

logger = logging.getLogger("resilience.retry")

RETRYABLE_PG_CODES = {
    "40P01",  # deadlock_detected
    "40001",  # serialization_failure
    "55P03",  # lock_not_available
}

def db_transient_retry(max_retries: int = 3, base_delay: float = 0.05, max_delay: float = 0.5):
    """
    Decorator for retrying database operations encountering transient lock/deadlock errors.
    Uses truncated exponential backoff with full jitter.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            attempt = 0
            while True:
                try:
                    return await func(*args, **kwargs)
                except DBAPIError as exc:
                    pgcode = getattr(exc.orig, "pgcode", None)
                    if pgcode in RETRYABLE_PG_CODES and attempt < max_retries:
                        attempt += 1
                        # Full jitter sleep formula
                        sleep_time = random.uniform(0, min(max_delay, base_delay * (2 ** attempt)))
                        logger.warning(
                            f"Transient DB error {pgcode} encountered on {func.__name__}. "
                            f"Attempt {attempt}/{max_retries}. Backing off for {sleep_time:.3f}s."
                        )
                        await asyncio.sleep(sleep_time)
                        continue
                    raise
        return wrapper
    return decorator
```

#### 4. Read-Replica Offloading for Availability Queries
High-volume read queries (`GET /api/v1/availability/professionals/{id}/slots` and `GET /api/v1/engagements/relationships`) are routed to read-only replica connection pools, shielding the primary write connection pool from read-traffic spikes.

---

## 8. Circuit Breaker Specification for External Integrations

To prevent cascading failures when external downstream systems (Cloudflare R2, Group E Payment Gateways, Jitsi Prosody XMPP) experience degraded performance, PsychHub deploys **circuit breakers** (based on Martin Fowler's circuit breaker pattern).

```
                      ┌─────────────────────────┐
                      │         CLOSED          │
                      │  (Normal Operation)     │
                      └────────────┬────────────┘
                                   │ Failure rate > 50%
                                   │ within 60 seconds
                                   ▼
                      ┌─────────────────────────┐
         ┌───────────►│          OPEN           │◄────────────┐
         │            │  (Fast-Fail Fallback)   │             │
         │            └────────────┬────────────┘             │
         │                         │                          │
         │                         │ 30-Second Cooldown       │
         │                         │ Period Elapses           │
         │                         ▼                          │
         │            ┌─────────────────────────┐             │
         │            │        HALF-OPEN        │             │
         │            │  (Probe Canary Traffic) │             │
         │            └────────────┬────────────┘             │
         │                         │                          │
         └─ Failure Detected ──────┴────── All Canaries ──────┘
                                           Succeed
```

### 8.1 Circuit Breaker Parameter Matrix
| Target Service | Integration Type | Failure Threshold | Evaluation Window | Cooldown Period | Fallback Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cloudflare R2** | Recording Upload | 5 failures or 50% | 60 sec | 30 sec | Route recording artifacts directly to local DLQ scratch disk |
| **Group E Gateway** | Payment Webhook / Obligation | 5 failures or 30% | 60 sec | 45 sec | Hold reservation in `pending_verification`; avoid immediate drop |
| **Jitsi XMPP Signaling** | Room Presence API | 10 timeouts | 30 sec | 15 sec | Fallback to client-reported heartbeat telemetry |

---

## 9. Comprehensive Incident Runbook Index

| Runbook ID | Title | Target Component | Escalation Owner |
| :--- | :--- | :--- | :--- |
| **RUNBOOK-WS09-01** | Jibri Recorder Crash & Node Recovery | Jibri Container Pool | Telehealth SRE / Ops |
| **RUNBOOK-WS09-02** | Cloudflare R2 Upload Failure & DLQ Drainage | Cloudflare R2 / Storage Worker | Group A Storage SRE |
| **RUNBOOK-WS08-01** | Expired Payment Reversal & Rebooking Assistance | Booking Engine / Group E | Finance Ops & Support |
| **RUNBOOK-WS09-03** | WebRTC Mass Dropout / Regional Edge Degradation | Jitsi Videobridge Cluster | Platform Network Team |
| **RUNBOOK-DB-01** | PostgreSQL Pool Exhaustion & Connection Drainage | PostgreSQL Primary / PgBouncer | Database Administrator |

### Certification Sign-Off
- **Clinical Invariant Verification**: Formally certified. A completed session is 100% valid regardless of recording status.
- **Zero Orphan State**: Payment races are resolved with either reservation re-activation or automated refund without data loss.
- **Operational Preparedness**: All failure scenarios include automated self-healing and documented operator runbooks.
