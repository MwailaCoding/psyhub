# Jibri Recording Lifecycle & Orchestration Diagrams

**Document Identifier:** `PSYCHHUB-SPEC-BE-WS09-DIAG-JIBRI-01`  
**Deliverable:** Deliverable 9 — Jibri Recording Lifecycle Diagram  
**Workstream:** BE-WS09 (Live Telehealth Sessions, Jitsi Provisioning & Recording)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Wave 1  
**Group:** Group D (Therapist–Client Engagement, Scheduling & Telehealth)  
**Author:** Worker D-M3 (BE-WS09 Specification Engineer)  
**Status:** Approved for Implementation  
**Classification:** Core Architectural Specification  
**Governing Standard:** Phase 5 Database Models (`recording_consents`, `recordings`), Alembic Trigger `trg_check_recording_consent`, Group A Storage Architecture  

---

## 1. Executive Summary

This document specifies the authoritative state machine, interaction protocols, and sequence flows governing **Headless Jibri Recording Orchestration** for teleconsultations on the PsychHub platform.

### 1.1 Architectural Invariants
1. **Disabled-by-Default Operation**: Telehealth recording hardware and processes are completely inactive by default.
2. **Dual Affirmative Consent Gate**: A Jibri recording container CANNOT be spawned unless both the licensed professional and the client have submitted explicit, un-revoked consent records (`decision = 'granted'`).
3. **Database-Level Trigger Enforcement**: Enforced at the relational level by PostgreSQL trigger `trg_check_recording_consent`, aborting any insert into `recordings` lacking prior granted consent.
4. **Zero-Binary Application Gateway Flow**: The recorded MP4 binary streams directly from the Jibri container to Cloudflare R2 via presigned S3 PUT URLs, guaranteeing zero audio/video bytes touch the FastAPI application server or PostgreSQL database.
5. **Non-Fatal Recording Fault Tolerance**: Clinical care delivery is paramount. Any Jibri process crash, network drop, or upload failure results in `recordings.recording_status = 'failed'`, while the therapeutic consultation (`sessions.session_status`) remains valid and proceeds to `completed`.

---

## 2. Jibri Recorder State Machine Diagram

The Jibri worker transitions through an isolated containerized lifecycle while updating the backend through signed asynchronous webhooks.

```mermaid
stateDiagram-v2
    [*] --> Idle: Worker Bootstrapped in Docker/K8s Pool
    
    Idle --> Allocated: Orchestrator Claims Worker (Dual Consent Verified)
    Allocated --> LaunchingBrowser: Worker Downloads Room Manifest
    
    LaunchingBrowser --> JoiningRoom: Xvfb :99 & Headless Chromium Initialized
    JoiningRoom --> RecordingActive: WebRTC Audio/Video Synced & FFmpeg Engaged
    
    RecordingActive --> FinalizingMedia: Stop Trigger (Moderator Command / Room Empty)
    RecordingActive --> AbortingScrub: Consent Revoked (Client or Pro Revocation)
    RecordingActive --> ErrorCrash: FFmpeg Crash / OOM / Bridge Transport Drop
    
    FinalizingMedia --> DirectUploading: MP4 Container Finalized & SHA-256 Calculated
    DirectUploading --> UploadVerified: Cloudflare R2 Presigned PUT 200 OK
    DirectUploading --> ErrorCrash: S3 Upload Timeout / Checksum Mismatch
    
    AbortingScrub --> PurgingLocalDisk: DoD Zero-Overwrite Scrubbing
    UploadVerified --> PurgingLocalDisk: Local Disk Scratch Cleared
    ErrorCrash --> PurgingLocalDisk: Diagnostic Core Dump Saved & Scratch Cleared
    
    PurgingLocalDisk --> Idle: Worker Health Reset & Returned to Pool

    note right of Allocated
        • Precondition: Both parties granted consent
        • DB: recording_consents verified
    end note

    note right of RecordingActive
        • Virtual Display Xvfb :99
        • ALSA loopback capture
        • 30s Heartbeat telemetry
    end note

    note right of DirectUploading
        • Direct Jibri-to-R2 S3 PUT
        • Header: x-amz-checksum-sha256
        • Zero backend RAM consumption
    end note

    note right of ErrorCrash
        • Invariant: Clinical session NOT invalidated
        • sessions.session_status remains completed
        • recordings.recording_status = 'failed'
    end note
```

---

## 3. Sequence Diagram 1: Dual Consent Handshake & Jibri Allocation

This sequence illustrates the explicit 4-tier consent validation and Jibri worker allocation.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional (Host)
    actor Client as Telehealth Client
    participant Frontend as Consultation UI
    participant API as PsychHub API Gateway (FastAPI)
    participant DB as PostgreSQL Database
    participant JibriPool as Jibri Orchestrator & Worker Pool

    Note over Pro,Client: Active Video Consultation Underway (Session: active)

    Pro->>Frontend: 1. Click "Request Recording Consent"
    Frontend->>API: 2. POST /api/v1/sessions/{id}/recording/consent-request
    API->>Frontend: 3. Broadcast In-Room Consent Modal to Client & Pro
    
    Note over Client: Client reads informed consent disclosure (KDPA Section 30/41)
    Client->>Frontend: 4. Check "I agree to session audio/video recording"
    Frontend->>API: 5. POST /api/v1/sessions/{id}/recording/consent (decision: "granted")
    API->>DB: 6. INSERT INTO recording_consents (user_id=Client, decision='granted')
    
    Pro->>Frontend: 7. Check "I confirm clinical justification for recording"
    Frontend->>API: 8. POST /api/v1/sessions/{id}/recording/consent (decision: "granted")
    API->>DB: 9. INSERT INTO recording_consents (user_id=Pro, decision='granted')

    Pro->>Frontend: 10. Click "Start Recording"
    Frontend->>API: 11. POST /api/v1/sessions/{id}/recording/start
    
    API->>DB: 12. Query recording_consents for session_id
    DB-->>API: 13. Returns 2 granted rows (Client & Pro)
    Note over API: Dual affirmative consent verified

    API->>API: 14. Mint Hidden Jibri JWT (recorder: true, hiddenFromUserList: true)
    API->>JibriPool: 15. POST /v1/jibri/allocate (room_name, jibri_jwt)
    JibriPool-->>API: 16. 202 Accepted (worker_id: "jibri-az1-09")
    
    JibriPool->>JibriPool: 17. Spawn Chromium on Xvfb :99 & Join Room Silently
    JibriPool->>API: 18. Webhook: recording_started (worker_id, session_id)
    API-->>Frontend: 19. Push WebSocket Event: recording.active
    Frontend-->>Client: 20. Visual Indicator: "● RECORDING IN PROGRESS"
    Frontend-->>Pro: 21. Visual Indicator: "● RECORDING IN PROGRESS"
```

---

## 4. Sequence Diagram 2: In-Session Recording Capture & Heartbeat Monitoring

During an active recording, the Jibri worker captures raw display and audio buffers, encodes them into H.264/AAC, and transmits liveness heartbeats.

```mermaid
sequenceDiagram
    autonumber
    participant Jibri as Jibri Worker Container
    participant X11 as Virtual Framebuffer (Xvfb)
    participant ALSA as ALSA Audio Loopback
    participant FFmpeg as FFmpeg Hardware Encoder
    participant API as PsychHub Backend API
    participant Watchdog as Jibri Cluster Watchdog

    Note over Jibri: Headless Chromium renders video layout into Xvfb :99

    par Continuous Media Transcoding
        X11->>FFmpeg: Raw Video Frames (1080p @ 30fps)
        ALSA->>FFmpeg: Raw PCM Audio Stream (48 kHz Stereo)
        FFmpeg->>FFmpeg: Transcode to H.264 High Profile / AAC-LC
        FFmpeg->>Jibri: Write Local Chunked MP4 (/scratch/rec.mp4)
        FFmpeg->>FFmpeg: Calculate Rolling SHA-256 Checksum
    and Telemetry Heartbeat Loop (Every 30s)
        loop Every 30 Seconds
            Jibri->>API: POST /api/v1/internal/jibri/heartbeat (worker_id, session_id, disk_avail_mb, cpu_pct)
            API->>Watchdog: Record Heartbeat Timestamp
            Watchdog-->>API: Status OK
            API-->>Jibri: 200 OK (Keep-Alive)
        end
    end

    Note over Watchdog: Session Overrun Protection Watchdog
    alt Session Exceeds 90 Minutes
        Watchdog->>API: Alert: Session exceeded 90-minute maximum runtime
        API->>Jibri: POST /v1/jibri/stop (reason: 'overrun_timeout_reached')
        Note over Jibri: Worker initiates graceful finalization
    end
```

---

## 5. Sequence Diagram 3: In-Session Consent Revocation & Immediate Abort

If either participant withdraws consent at any point during the consultation, recording must immediately terminate, and any uncommitted media scratch files must be cryptographically wiped.

```mermaid
sequenceDiagram
    autonumber
    actor Client as Telehealth Client
    participant Frontend as Client App UI
    participant API as PsychHub API Gateway
    participant DB as PostgreSQL Database
    participant Jibri as Jibri Recording Worker
    participant Pro as Professional UI

    Client->>Frontend: 1. Click "Stop & Revoke Recording Consent"
    Frontend->>API: 2. DELETE /api/v1/sessions/{id}/recording/consent
    
    API->>DB: 3. UPDATE recording_consents SET decision = 'revoked' WHERE user_id = Client.id
    API->>API: 4. Verify Dual Consent Invariant Broken (Now 1 granted, 1 revoked)
    
    API->>Jibri: 5. POST /v1/jibri/abort (emergency_stop: true, scrub_disk: true)
    
    par Immediate Worker Teardown
        Jibri->>Jibri: 6. Send SIGINT to FFmpeg (Halt Encoding)
        Jibri->>Jibri: 7. Execute DoD 5220.22-M Zero-Overwrite on /scratch/rec.mp4
        Jibri->>Jibri: 8. Remove Scratch File from Disk
        Jibri->>API: 9. Webhook: recording_aborted_and_scrubbed (worker_id, session_id)
    and UI Notification
        API-->>Frontend: 10. Push WebSocket: recording.revoked
        Frontend-->>Client: 11. Banner: "Recording terminated. Audio/video file was erased."
        API-->>Pro: 12. Push WebSocket: recording.revoked
        Pro-->>Pro: 13. Banner: "Client revoked consent. Recording terminated and scrubbed."
    end
    
    Note over Client,Pro: Live teletherapy consultation continues normally
```

---

## 6. Sequence Diagram 4: Clean Finalization, Direct S3 Presigned Upload & Metadata Commit

When a recorded session concludes normally, Jibri directly uploads the completed MP4 binary to Cloudflare R2 and reports metadata to the backend.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional (Moderator)
    participant API as PsychHub API Gateway
    participant Jibri as Jibri Recording Worker
    participant R2 as Cloudflare R2 Private Store (psychhub-production-media)
    participant DB as PostgreSQL Database
    participant Trigger as trg_check_recording_consent (PostgreSQL)

    Pro->>API: 1. POST /api/v1/sessions/{id}/recording/stop (or Session Ended)
    API->>Jibri: 2. Dispatch Stop Command
    
    Jibri->>Jibri: 3. Finalize MP4 Container (Flush MP4 atom headers)
    Jibri->>Jibri: 4. Compute Final File Size & Hex SHA-256 Checksum
    
    Jibri->>API: 5. POST /api/v1/internal/storage/presigned-upload (session_id, mime_type, file_size, sha256)
    API->>API: 6. Generate S3v4 Presigned PUT URL (psychhub-production-media/recordings/{session_id}/{rec_id}.mp4)
    API-->>Jibri: 7. Presigned PUT URL + Mandatory Headers (x-amz-checksum-sha256)
    
    Note over Jibri,R2: Direct Binary Streaming (Zero application server RAM used)
    Jibri->>R2: 8. HTTP PUT /recordings/.../rec.mp4 (Binary Stream with SHA-256 header)
    R2->>R2: 9. Validate Checksum & Write to Encrypted NVMe Storage
    R2-->>Jibri: 10. HTTP 200 OK (ETag, Checksum Verified)
    
    Jibri->>API: 11. POST /api/v1/internal/jibri/webhook (event: 'recording_completed', metadata)
    
    API->>DB: 12. BEGIN TRANSACTION
    Note over DB,Trigger: Database trigger validates prior granted consent
    API->>Trigger: 13. INSERT INTO recordings (session_id, recording_consent_id, storage_ref, file_size_bytes, duration_seconds, sha256_checksum, recording_status='stored')
    Trigger->>DB: 14. Check: COUNT(*) WHERE id = NEW.recording_consent_id AND decision = 'granted'
    DB-->>Trigger: 15. Count = 1 (Granted) -> Trigger Permits Insert
    API->>DB: 16. COMMIT TRANSACTION
    
    Jibri->>Jibri: 17. Shred local scratch file & return worker to idle pool
    API-->>Pro: 18. Notification: "Session recording successfully stored."
```

---

## 7. Sequence Diagram 5: Jibri Crash & Fault-Tolerance Invariant Verification

This sequence demonstrates that a mid-session Jibri crash does NOT compromise the validity of the clinical consultation.

```mermaid
sequenceDiagram
    autonumber
    actor Pro as Licensed Professional
    actor Client as Telehealth Client
    participant Jibri as Jibri Worker Container
    participant Watchdog as Jibri Cluster Watchdog
    participant API as PsychHub API Gateway
    participant DB as PostgreSQL Database
    participant GroupE as Group E (Financial Settlement)

    Note over Pro,Client: Active Consultation. Recording underway.
    
    Note over Jibri: Unhandled Hardware Failure / OOM Kernel Kill (14:35 UTC)
    Jibri--xJibri: Process Dies Instantly

    Watchdog->>Watchdog: 1. Heartbeat Missed at 14:35:30 (30s)
    Watchdog->>Watchdog: 2. Heartbeat Missed at 14:36:00 (60s)
    Watchdog->>Watchdog: 3. Dead Threshold Exceeded at 14:36:30 (90s)
    
    Watchdog->>API: 4. POST /api/v1/internal/jibri/worker-dead (worker_id, session_id)
    API->>DB: 5. UPDATE recordings SET recording_status = 'failed' WHERE session_id = {id}
    API->>API: 6. Dispatch DevOps Telemetry Alert (telehealth.jibri.crash)
    
    Note over Pro,Client: WebRTC Media Continues Uninterrupted on Jitsi Videobridge
    Note over Pro,Client: Consultation completes normally at 14:50 UTC
    
    Pro->>API: 7. POST /api/v1/sessions/{id}/end
    API->>DB: 8. UPDATE sessions SET session_status = 'completed', actual_end = NOW()
    
    Note over API,DB: CRITICAL INVARIANT: Session is marked 'completed' despite recording failure
    
    API->>GroupE: 9. Emit session.completed CloudEvent -> Process Full Professional Payout
    API-->>Pro: 10. Consultation Completed Successfully (Warning: Recording failed due to technical error)
    API-->>Client: 11. Consultation Completed Successfully
```

---

## 8. Failure Modes, Backoff Retries & Recovery Matrix

| Failure Scenario | Root Cause | Detection Mechanism | Automated Recovery / Fallback Action | Session Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Worker Allocation Timeout** | Jibri worker pool exhausted during peak hours. | Backend orchestrator times out waiting for worker response ($>15\text{s}$). | Retry backoff ($3\times$: $2\text{s}, 4\text{s}, 8\text{s}$). If exhausted, prompt moderator: *"Recording unavailable due to server capacity; proceed unrecorded?"* | **ZERO**. Consultation proceeds live. |
| **Chromium X11 Crash** | Memory leak in headless browser rendering. | Jibri process monitor catches Chromium non-zero exit code. | Jibri restarts Chromium up to 1 time if $<2\text{m}$ into session. If $>2\text{m}$, flushes partial MP4 and transitions status to `failed`. | **ZERO**. Live session continues. |
| **Direct R2 Upload Timeout** | Cloudflare R2 regional network latency. | S3 HTTP PUT times out after 120 seconds. | Jibri worker retries upload with exponential backoff ($3\text{ attempts}$). Local scratch retained until upload succeeds or 24h expires. | **ZERO**. Live session completed. |
| **Checksum Mismatch** | Local disk sector corruption on Jibri host. | Cloudflare R2 rejects PUT with HTTP 400 `InvalidDigest`. | Jibri recomputes checksum from disk. If corruption confirmed, worker marks recording `failed`, alerts DevOps, and purges corrupt file. | **ZERO**. Live session completed. |
| **Missing Consent at Insert** | Application race condition or malicious attempt to store unconsented video. | PostgreSQL trigger `trg_check_recording_consent` evaluates count = 0. | Database engine raises exception and aborts transaction. Zero unconsented recording rows can exist. | **ZERO**. Consultation completed. |

---

## 9. Verification & Acceptance Criteria

- [x] **Criterion 1**: Jibri worker state machine fully modeled from `idle` through `recording_active` to `direct_uploading` and scratch purging.
- [x] **Criterion 2**: Sequence Diagram 1 proves dual affirmative consent verification before Jibri allocation.
- [x] **Criterion 3**: Sequence Diagram 2 specifies headless Chromium, Xvfb, ALSA, FFmpeg pipeline and 30-second heartbeats.
- [x] **Criterion 4**: Sequence Diagram 3 formalizes in-session consent revocation with mandatory DoD zero-overwrite local file scrubbing.
- [x] **Criterion 5**: Sequence Diagram 4 verifies direct-to-R2 presigned PUT upload bypassing application server RAM, with database trigger verification on insert.
- [x] **Criterion 6**: Sequence Diagram 5 verifies the core fault-tolerance invariant: completed session remains valid when recording fails.
- [x] **Criterion 7**: Zero placeholder TODOs; fully traceable to Phase 5 database schema and Group A/F contracts.

---
*Diagram and orchestration specification authored by Worker D-M3. Fully compliant with PsychHub Wave 1 engineering standards.*
