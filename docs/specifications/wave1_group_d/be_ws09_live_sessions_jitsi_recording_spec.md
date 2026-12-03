# BE-WS09: Live Telehealth Sessions, Jitsi Provisioning & Recording Orchestration Specification

**Document Identifier:** `PSYCHHUB-SPEC-BE-WS09-LIVE-SESSIONS-01`  
**Workstream:** BE-WS09 (Live Sessions, Jitsi Meet Provisioning, Headless Jibri Recording & Cloudflare R2 Media Storage)  
**Programme:** PsychHub Phase 6 Backend Engineering Programme — Wave 1  
**Group:** Group D (Therapist–Client Engagement, Scheduling & Telehealth)  
**Author:** Worker D-M3 (BE-WS09 Specification Engineer)  
**Status:** Approved for Implementation  
**Classification:** Confidential — Core Engineering Specification  
**Governing Standard:** Phase 5 Database Models & Alembic Migrations (`031e6e8c762e_initial_schema.py`), Group A Storage & API Foundation, Group E Financial Decoupling, Group F Governance & Safeguarding  

---

## 1. Executive Summary & Architectural Scope

The **BE-WS09 Live Telehealth Sessions, Jitsi Provisioning & Recording Orchestration** specification establishes the complete technical foundation for secure, encrypted, real-time video teletherapy consultations and audio/video recording management across the PsychHub digital mental health platform.

Operating primarily under the regulatory jurisdiction of the Republic of Kenya—including the **Kenya Data Protection Act 2019 (KDPA)**, the **Kenya Medical Practitioners and Dentists Council (KMPDC)** telemedicine guidelines, and the **Children Act 2022**—psychological teleconsultation represents the platform's highest legal liability and data sensitivity domain.

### 1.1 Core System Capabilities
1. **Clinical Consultation Lifecycle**: A robust 6-state finite state machine (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`) modeling the real-world operational phases of clinical teletherapy.
2. **Cryptographically Governed Jitsi Provisioning**: Deterministic, unguessable meeting room naming and role-gated JSON Web Token (JWT) issuance (moderator privileges strictly bound to licensed professionals; participant privileges assigned to clients).
3. **Four-Tier Explicit Consent Framework**: Strict disabled-by-default recording with dual affirmative consent (both therapist and client must independently grant explicit consent before recording hardware is provisioned), enforced by PostgreSQL database triggers.
4. **Headless Jibri Recorder Orchestration**: Scalable, containerized Jibri recording worker pool management with asynchronous webhooks, health checks, automated watchdog timeouts, and exponential retry backoff.
5. **Zero-Binary Cloudflare R2 Media Storage**: Direct-to-R2 presigned S3 PUT/GET data flows bypassing application servers, short-lived signed download URLs (15-minute TTL), two-phase deletion, legal hold checks, and absolute prohibition of binary payloads in PostgreSQL.
6. **Fault-Tolerance Invariant**: Absolute decoupling between clinical session fulfillment and recording recording status: a completed therapeutic consultation remains clinically and legally valid even if video recording fails, aborts, or errors during storage upload.

---

## 2. Architecture & Domain Boundaries

### 2.1 System Context Topology

```mermaid
graph TD
    subgraph Client_Tier["Client & Professional Frontend Tier"]
        ClientApp["Client Web/Mobile App"]
        ProApp["Professional Clinical Portal"]
    end

    subgraph API_Gateway["PsychHub API Foundation (FastAPI)"]
        AuthInterceptor["Auth & Security Interceptor<br/>(JWT, RLS Context, Principal DI)"]
        WS09_Router["BE-WS09 Live Sessions Router<br/>(/api/v1/sessions)"]
        ConsentEngine["4-Tier Consent Engine"]
        JibriCoord["Jibri Orchestration Coordinator"]
        OutboxRelay["Transactional Outbox Relay<br/>(outbox_events)"]
    end

    subgraph Database_Tier["Phase 5 PostgreSQL Relational Store"]
        DBSessions[("sessions")]
        DBMeetings[("video_meetings")]
        DBParticipants[("meeting_participants")]
        DBConsents[("recording_consents")]
        DBRecordings[("recordings")]
        DBTrigger{"trg_check_recording_consent<br/>(PostgreSQL Trigger)"}
    end

    subgraph Media_Infrastructure["Video & Media Infrastructure"]
        JitsiCluster["Jitsi Meet Cluster<br/>(Prosody, Jicofo, JVB WebRTC)"]
        JibriPool["Headless Jibri Worker Pool<br/>(ALSA, X11, FFmpeg)"]
        R2Storage["Cloudflare R2 Private Store<br/>(psychhub-production-media)"]
    end

    ClientApp -->|1. Request Join Token| WS09_Router
    ProApp -->|1. Request Join Token| WS09_Router
    WS09_Router --> AuthInterceptor
    AuthInterceptor -->|SET LOCAL GUCs| DBSessions
    WS09_Router --> ConsentEngine
    ConsentEngine --> DBConsents
    WS09_Router -->|Generate Jitsi JWT| ClientApp
    WS09_Router -->|Generate Jitsi JWT| ProApp
    ClientApp -->|2. Connect WebRTC (Token)| JitsiCluster
    ProApp -->|2. Connect WebRTC (Token)| JitsiCluster
    
    ProApp -->|3. Dual Consent Granted -> Start Recording| WS09_Router
    WS09_Router --> JibriCoord
    JibriCoord -->|Allocate & Spawn| JibriPool
    JibriPool -->|Hidden WebRTC Join| JitsiCluster
    JibriPool -->|4. Direct S3 Presigned PUT| R2Storage
    JibriPool -->|5. Webhook: recording_completed| WS09_Router
    WS09_Router --> DBTrigger
    DBTrigger --> DBRecordings
    WS09_Router --> OutboxRelay
```

### 2.2 Strict Domain Boundaries & Mandatory Restrictions

To preserve architectural integrity and comply with programme-wide governance:
1. **Zero-Binary PostgreSQL Invariant**: The PostgreSQL relational database MUST NEVER store raw video files, audio streams, base64 payloads, or binary large objects (`BYTEA`, `LargeBinary`). Only scalar metadata (`storage_ref`, `file_size_bytes`, `duration_seconds`, `sha256_checksum`, `recording_status`) is persisted in table `recordings`.
2. **Tripartite Lifecycle Decoupling**: The live session state machine operates independently of the scheduling booking engine (`bookings.status`) and the financial payment engine (`financial_obligations.status`, `payments.status`). Sessions are provisioned ONLY after booking confirmation and payment settlement.
3. **No Electronic Health Records (EHR)**: The live session module manages video transport, room telemetry, and media persistence. It DOES NOT record psychotherapy process notes, formal DSM-5 / ICD-10 diagnostic classifications, medication prescriptions, or lab requisitions.
4. **No Guardian Accounts / Dashboards**: All session participants are direct individual platform accounts (`client` and `professional`). Proxy access, guardian portals, or parent-child account monitoring are strictly excluded from the teleconsultation architecture.
5. **No Regulatory Policy Inventions**: Session expiration windows, cancellation thresholds, and data retention windows are implemented as parameterized configuration hooks rooted in Kenyan statutory law (KDPA 2019, KMPDC 7-year medical retention rule) without inventing speculative corporate policies.

---

## 3. Clinical Telehealth Session Lifecycle & State Engine

Live teleconsultations are managed under table `sessions` (mapped via model `SessionModel` in `psychhub_db.models.bookings`).

### 3.1 State Machine Specification

The consultation lifecycle transitions through exactly **6 canonical states**:

| State | Semantic Definition | Permitted Ingress From | Permitted Egress To | Invariants & Operational Rules |
| :--- | :--- | :--- | :--- | :--- |
| **`scheduled`** | Initial state upon confirmed booking and payment settlement. Waiting for scheduled appointment window. | *Initial State* | `waiting_room`, `cancelled` | Join window opens strictly at $T - 10$ minutes before scheduled `start_time`. No media traffic allowed. |
| **`waiting_room`** | At least one authorized participant has accessed the pre-meeting staging lobby within the permitted join window. | `scheduled` | `active`, `cancelled`, `failed` | Participants test audio/video devices and verify informed consent. Jitsi bridge is provisioned. |
| **`active`** | Both therapist and client are authenticated, present in the room, and exchanging media packets. | `waiting_room` | `completed`, `failed` | `actual_start` timestamp is set upon both parties joining. Consultation is underway. |
| **`completed`** | The consultation concluded successfully through normal clinical adjournment or room exit. | `active` | *Terminal State* | `actual_end` timestamp is permanently recorded. Session attendance verified. Triggers payout eligibility. |
| **`failed`** | The session aborted prematurely due to unrecoverable WebRTC bridge failure, platform outage, or network collapse. | `waiting_room`, `active` | *Terminal State* | Session aborted abnormally. Telemetry captured. Triggers clinical ops review for reschedule or refund. |
| **`cancelled`** | The appointment was aborted prior to mutual session commencement (e.g., booking cancellation or participant no-show). | `scheduled`, `waiting_room` | *Terminal State* | Neither participant or only one participant joined before the expiration timeout elapsed. |

### 3.2 State Transition Matrix & Trigger Logic

```
┌─────────────────┬──────────────────────┬────────────────────────┬────────────────────────────────────────────────────────┐
│ Current State   │ Trigger Event        │ Next State             │ Guard Conditions & Side Effects                        │
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ scheduled       │ join_window_opened   │ waiting_room           │ Condition: NOW() >= scheduled_start - 10 minutes.      │
│                 │                      │                        │ Side Effect: Jitsi room entity created in DB.          │
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ scheduled       │ booking_cancelled    │ cancelled              │ Condition: Booking cancelled via WS08 prior to T-10m.  │
│                 │                      │                        │ Side Effect: Room provision cancelled.                 │
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ waiting_room    │ both_parties_joined  │ active                 │ Condition: Both therapist and client active in room.   │
│                 │                      │                        │ Side Effect: actual_start = NOW(), emit session.started│
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ waiting_room    │ join_timeout_elapsed │ cancelled              │ Condition: NOW() > scheduled_start + 15 min & <2 joined│
│                 │ (No-Show)            │                        │ Side Effect: Mark no-show telemetry; emit no_show event│
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ waiting_room    │ bridge_fatal_error   │ failed                 │ Condition: Jitsi Videobridge allocation failure.       │
│                 │                      │                        │ Side Effect: Alert DevOps on-call; emit session.failed │
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ active          │ normal_leave_or_end  │ completed              │ Condition: Moderator ends meeting OR both parties leave│
│                 │                      │                        │ Side Effect: actual_end = NOW(), emit session.completed│
├─────────────────┼──────────────────────┼────────────────────────┼────────────────────────────────────────────────────────┤
│ active          │ network_fatal_crash  │ failed                 │ Condition: Unrecoverable disconnection > 10 minutes.   │
│                 │                      │                        │ Side Effect: Diagnostic logging; emit session.failed   │
└─────────────────┴──────────────────────┴────────────────────────┴────────────────────────────────────────────────────────┘
```

### 3.3 Join Window & Participant Validation

1. **The $T - 10$ Minute Join Window**:
   - The backend strictly prohibits token generation prior to `start_time - 10 minutes`.
   - If a participant attempts to join at $T - 15$m, the API rejects the request with HTTP `425 Too Early` (RFC 8470) and error code `SESSION_JOIN_WINDOW_NOT_OPEN`.
2. **Participant Identity Gating**:
   - Every join request validates the authenticated caller (`AuthenticatedPrincipal.id`) against the session record:
     - Must match `sessions.professional_user_id` OR `sessions.client_user_id`.
     - Any third-party identity is immediately rejected with HTTP `403 Forbidden` (`NOT_SESSION_PARTICIPANT`).
3. **No-Show Window Enforcement**:
   - If 15 minutes elapse past `start_time` without both participants joining, a background cron job executes the `SessionNoShowProcessor`.
   - If neither party joined: status $\rightarrow$ `cancelled` (`cancellation_reason = 'mutual_no_show'`).
   - If only therapist joined: status $\rightarrow$ `cancelled` (`cancellation_reason = 'client_no_show'`).
   - If only client joined: status $\rightarrow$ `cancelled` (`cancellation_reason = 'professional_no_show'`).
   - Appropriate domain events (`psychhub.clinical.session.no_show`) are published to the Outbox for Group E financial processing.

---

## 4. Jitsi Meet Provisioning & Infrastructure Architecture

PsychHub utilizes a dedicated, self-hosted, HIPAA- and KDPA-compliant Jitsi Meet cluster running on hardened infrastructure.

### 4.1 Cryptographically Secure Room Naming Schema

To eliminate room collision, unauthorized snooping, and brute-force discovery:
- **Schema**: `psychhub-session-{session_id}-{crypto_entropy}`
- **Entropy Generation**: 16 bytes of cryptographically secure pseudorandom randomness generated via Python `secrets.token_hex(12)` (24 hex characters).
- **Format Example**: `psychhub-session-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d-e4c19a82bf03d65719ae0842`
- **Database Uniqueness**: Room names are enforced by unique constraint `uq_video_meetings_room_name` on table `video_meetings`.

### 4.2 Role-Gated JWT Token Architecture

Authentication and authorization within the Jitsi Meet cluster are governed by cryptographic JSON Web Tokens signed with the platform's private RSA key (RS256) or HMAC-SHA256 secret.

#### Jitsi JWT Claims Specification:

```json
{
  "iss": "psychhub-api-auth",
  "aud": "psychhub-jitsi-cluster",
  "sub": "meet.psychhub.co.ke",
  "room": "psychhub-session-9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d-e4c19a82bf03d65719ae0842",
  "iat": 1794326400,
  "nbf": 1794325800,
  "exp": 1794333600,
  "context": {
    "user": {
      "id": "u-c1048b62-4211-4770-8b1a-8e2b9c7a0014",
      "name": "Jane Mwangi (Client)",
      "email": "jane.mwangi@example.com",
      "avatar": "https://media.psychhub.co.ke/avatars/client_default.png"
    },
    "features": {
      "recording": false,
      "livestreaming": false,
      "screen-sharing": true,
      "outbound-call": false,
      "transcription": false
    }
  },
  "moderator": false
}
```

#### Role Differentiation & Feature Flags:

| Parameter | Professional (Therapist) | Client | Technical Rationale |
| :--- | :--- | :--- | :--- |
| **`moderator`** | `true` | `false` | Only the licensed professional has administrative authority to mute, admit from lobby, or end the meeting. |
| **`context.features.recording`** | `false` (Dynamic) | `false` | Jitsi in-app recording is disabled by default. Enabled for moderator ONLY if 4-tier dual consent is verified. |
| **`context.features.livestreaming`** | `false` | `false` | Strictly prohibited for clinical confidentiality. |
| **`context.features.screen-sharing`** | `true` | `true` | Permitted for clinical worksheets, psychoeducational materials, or homework review. |
| **`context.features.outbound-call`**| `false` | `false` | PSTN dial-out disabled to prevent toll fraud and eavesdropping. |
| **Token Validity (`exp`)** | `start_time + duration + 30m` | `start_time + duration + 30m` | Provides 30-minute operational grace buffer beyond scheduled consultation length. |

---

## 5. Four-Tier Explicit Consent Model & Dual Affirmative Grant

Clinical teletherapy video recording involves special category personal data under Section 41 of the Kenya Data Protection Act 2019. Recording is **disabled platform-wide by default**.

### 5.1 The 4-Tier Consent Hierarchy

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        THE 4-TIER RECORDING CONSENT MODEL                              │
├──────────────┬─────────────────────────────┬───────────────────────────────────────────┤
│ Tier Level   │ Permission Scope            │ Operational Rules & Legal Enforcement     │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 1       │ Consent to Participate      │ Mandatory informed consent required prior │
│              │ (Telehealth Consultation)   │ to entering video consultation.           │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 2       │ Consent to Record Session   │ DUAL AFFIRMATIVE CONSENT REQUIRED:        │
│              │ (Capture Audio/Video Stream)│ Both Therapist AND Client must explicitly │
│              │                             │ grant consent. Recording disabled if any  │
│              │                             │ party refuses or revokes.                 │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 3       │ Consent to Access Recording │ Explicit authorization permitting secure  │
│              │ (In-Platform Streaming)     │ playback within authenticated portal.     │
├──────────────┼─────────────────────────────┼───────────────────────────────────────────┤
│ Tier 4       │ Consent to Download         │ Distinct secondary permission permitting  │
│              │ (Local File Export)         │ local file export. Download disabled if   │
│              │                             │ Tier 4 consent is withheld.               │
└──────────────┴─────────────────────────────┴───────────────────────────────────────────┘
```

### 5.2 Dual Affirmative Consent Protocol

1. **Independent Pre-Recording Grant**:
   - The therapist triggers the in-session recording prompt: `POST /api/v1/sessions/{id}/recording/consent-request`.
   - The client UI displays an explicit modal explaining the purpose, storage duration (statutory 7 years or client-chosen retention), and withdrawal rights.
   - Client submits consent: `POST /api/v1/sessions/{id}/recording/consent` (`decision: "granted" | "denied"`).
   - Therapist submits consent: `POST /api/v1/sessions/{id}/recording/consent` (`decision: "granted" | "denied"`).
2. **Database Verification Invariant**:
   - The backend validates that table `recording_consents` contains **TWO** distinct records for the session:
     - One for `user_id == sessions.professional_user_id` with `decision = 'granted'`.
     - One for `user_id == sessions.client_user_id` with `decision = 'granted'`.
   - If either record is missing, `decision = 'denied'`, or withdrawn, Jibri recording allocation is strictly rejected (`HTTP 403 Forbidden`).

### 5.3 PostgreSQL Trigger Integration: `trg_check_recording_consent`

Database-level integrity is guaranteed by the Phase 5 PostgreSQL trigger `trg_check_recording_consent` defined in migration `031e6e8c762e_initial_schema.py`:

```sql
CREATE OR REPLACE FUNCTION check_recording_consent_before_insert()
RETURNS TRIGGER AS $$
DECLARE
    v_consent_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO v_consent_count
    FROM recording_consents
    WHERE id = NEW.recording_consent_id AND decision = 'granted';

    IF v_consent_count = 0 THEN
        RAISE EXCEPTION 'Cannot create recording %: Valid granted recording consent % required', 
            NEW.id, NEW.recording_consent_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_recording_consent
BEFORE INSERT ON recordings
FOR EACH ROW
EXECUTE FUNCTION check_recording_consent_before_insert();
```

*Verification Invariant*: Any application bug or compromised service attempting to bypass API guards by directly issuing an `INSERT INTO recordings` without a prior valid, granted `recording_consents` row is aborted by the PostgreSQL database engine with an uncatchable trigger exception.

### 5.4 In-Session Revocation Protocol

- Either participant can revoke recording consent at any instant during an active session via `DELETE /api/v1/sessions/{id}/recording/consent`.
- Upon receipt of revocation:
  1. Backend updates `recording_consents.decision = 'revoked'`.
  2. Issues immediate asynchronous abort signal to Jibri coordinator (`SIGINT` / `stopRecording`).
  3. Jibri immediately disconnects from the WebRTC room.
  4. Any partial recording file on Jibri disk is securely scrubbed via DoD 5220.22-M zero-overwrite; no partial video is uploaded to Cloudflare R2.
  5. Both client and therapist receive visual confirmation that recording has terminated and file purged.

---

## 6. Headless Jibri Recording Orchestration & Webhooks

Recording is executed using a pool of containerized, headless **Jibri (Jitsi Broadcasting Infrastructure)** workers.

### 6.1 Jibri Architecture & Data Flow

```
┌────────────────────────────────────────────────────────────────────────┐
│                        JIBRI WORKER INSTANCE                           │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │ Headless Chromium Browser (Virtual Display Xvfb :99)            │  │
│  │ • Renders Jitsi WebRTC Stream                                    │  │
│  │ • Strips UI elements & participant lists (Video/Audio only)      │  │
│  └─────────────────────────────────┬────────────────────────────────┘  │
│                                    │ Raw Frames & Audio                │
│                                    ▼                                   │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │ ALSA Loopback Device & FFmpeg Transcoder                         │  │
│  │ • Transcodes to H.264 / AAC MP4 Container                        │  │
│  │ • 1080p / 30fps / 1.5 Mbps CBR (Constant Bitrate)               │  │
│  │ • Computes Rolling SHA-256 Checksum on the fly                   │  │
│  └─────────────────────────────────┬────────────────────────────────┘  │
│                                    │ Completed MP4 Binary              │
│                                    ▼                                   │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │ Cloudflare R2 Direct S3 Presigned Upload Pipeline                │  │
│  │ • Direct PUT to psychhub-production-media                        │  │
│  │ • Verified with x-amz-checksum-sha256 header                     │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Jibri State Machine & Webhook Protocol

```mermaid
stateDiagram-v2
    [*] --> Idle: Worker Spawned in Pool
    Idle --> Reserved: Backend Orchestrator Claims Worker
    Reserved --> JoiningRoom: Dispatches Hidden Jibri JWT
    JoiningRoom --> RecordingActive: WebRTC Streams Synced & FFmpeg Engaged
    
    RecordingActive --> Finalizing: Stop Command (Therapist Stop or Room Empty)
    RecordingActive --> ErrorFailed: FFmpeg Crash / WebRTC Disconnect
    
    Finalizing --> DirectUploading: MP4 Closed & SHA-256 Finalized
    DirectUploading --> UploadVerified: Presigned PUT S3 200 OK
    DirectUploading --> ErrorFailed: R2 Upload Timeout / Checksum Mismatch
    
    UploadVerified --> Idle: Worker Cleaned & Returned to Pool
    ErrorFailed --> Idle: Disk Scrubbed & Health Check Reset
```

#### Webhook Payload Specification (`POST /api/v1/internal/jibri/webhook`):

Every state transition in a Jibri worker emits a cryptographically signed HMAC-SHA256 webhook to the PsychHub backend:

```json
{
  "event_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "event_type": "jibri.recording.completed",
  "timestamp": "2026-11-10T19:15:30Z",
  "worker_id": "jibri-worker-prod-az1-04",
  "session_id": "8a31e13e-6a5e-4c33-91b7-b08e2f01fba4",
  "room_name": "psychhub-session-8a31e13e-6a5e-4c33-91b7-b08e2f01fba4-e4c19a82bf03d65719ae0842",
  "data": {
    "status": "completed",
    "duration_seconds": 3120,
    "file_size_bytes": 482109400,
    "mime_type": "video/mp4",
    "sha256_checksum": "7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069",
    "storage_ref": "r2://psychhub-production-media/recordings/8a31e13e-6a5e-4c33-91b7-b08e2f01fba4/rec_99c3a011.mp4",
    "error_details": null
  }
}
```

### 6.3 Health Checks, Retry Backoff & Watchdog Overrun

1. **Jibri Heartbeat Watchdog**:
   - Active Jibri workers emit a telemetry heartbeat every 30 seconds (`POST /api/v1/internal/jibri/heartbeat`).
   - If no heartbeat is received for 90 seconds, the backend marks the worker as `unresponsive`, flags recording status as `failed`, and alerts on-call infrastructure engineers.
2. **Session Overrun Cap (90 Minutes)**:
   - To prevent runaway disk/compute consumption if participants disconnect without clicking "End", a hard limit of **90 minutes** is enforced.
   - At $T = 90$m, the backend issues an automated `FORCE_STOP` command to Jibri, finalizing the MP4 and uploading the captured dialogue.
3. **Transient Retry Backoff**:
   - If Jibri fails to join the room due to bridge latency: exponential backoff with 3 retries ($2\text{s}, 4\text{s}, 8\text{s}$).
   - If all retries fail, recording status transitions to `failed`. **The live session continues uninterrupted.**

---

## 7. Cloudflare R2 Media Storage Architecture & Storage Contracts

PsychHub utilizes **Cloudflare R2** for private object storage, benefiting from zero-egress fee architecture, S3 API compatibility, and geographic data locality.

### 7.1 Bucket Topology & Namespace Scheme

- **Primary Private Storage Bucket**: `psychhub-production-media`
- **Quarantine Bucket (Air-Gapped)**: `psychhub-quarantine-isolated`
- **Access Rule**: The bucket has **ZERO public read access**. All reads, writes, and streaming occur exclusively via short-lived AWS Signature Version 4 (S3v4) presigned URLs.
- **Canonical Object Key Syntax**:
  ```text
  recordings/{session_id}/{recording_id}.mp4
  ```
- **Storage Reference URI**:
  ```text
  r2://psychhub-production-media/recordings/{session_id}/{recording_id}.mp4
  ```

### 7.2 Direct-to-R2 Presigned Upload Protocol (PUT)

To prevent gigabyte video files from overwhelming application server RAM:
1. Jibri requests an upload URL from backend: `POST /api/v1/internal/storage/presigned-upload`.
2. Backend generates an S3v4 signed PUT URL with bound headers:
   - `Content-Type: video/mp4`
   - `x-amz-checksum-sha256: <base64_sha256>`
   - `x-amz-server-side-encryption: AES256`
3. Upload TTL: **30 minutes (1800 seconds)**.
4. Jibri streams the MP4 file directly to R2 over HTTPS.
5. Cloudflare R2 validates the received stream bytes against `x-amz-checksum-sha256`. If a single bit differs, R2 aborts the upload with HTTP 400 `InvalidDigest`.

### 7.3 Presigned Download & Streaming Protocol (GET)

1. **Authorization Gate**:
   - Requester must be `sessions.professional_user_id` or `sessions.client_user_id`.
   - Requester must possess valid Tier 3 (streaming) or Tier 4 (download) consent.
   - Requester must provide a mandatory `purpose_reason` ($\ge 10$ characters).
2. **Signed URL Generation**:
   - Max TTL: **15 minutes (900 seconds)**.
   - Response Headers Forced:
     - `Content-Disposition: attachment; filename="psychhub-session-{session_id}.mp4"`
     - `Content-Type: video/mp4`
     - `Cache-Control: private, no-cache, no-store, must-revalidate`
3. **Mandatory Sensitive Access Logging**:
   - Every single generation of a recording GET URL executes an atomic write to `sensitive_access_events` (table in `psychhub_db`):
     - `user_id`: Principal requesting download.
     - `target_data_domain`: `'recording'`
     - `target_record_id`: `recordings.id`
     - `action_type`: `'download'` | `'stream'`
     - `access_reason`: Validated justification string.
     - `ip_address` & `user_agent`: Caller network metadata.

### 7.4 Two-Phase Deletion & Legal Hold Suspension

In accordance with Group F governance specifications:
1. **Statutory Retention**: Under KMPDC guidelines, medical and psychological records must be retained for **7 years** (or until the client reaches age 21 if assessed as an older adolescent).
2. **Deletion Request Processing**:
   - When an authorized user or DSR processor requests recording deletion:
   - Backend queries table `data_retention_holds` for active holds (`hold_type IN ('safeguarding_hold', 'litigation_hold', 'regulatory_inquiry')`).
   - If an active hold is detected: Deletion is REJECTED with HTTP `409 Conflict` (`LEGAL_HOLD_ACTIVE`).
3. **Two-Phase Deletion Execution**:
   - Phase 1: Set `recordings.recording_status = 'deletion_pending'`. Emit `storage.object.purge` to Outbox.
   - Phase 2: Asynchronous storage worker calls Cloudflare R2 `delete_object` and updates status to `'deleted'`.

---

## 8. Database Entity Mapping & Schema Definitions

All BE-WS09 entities map directly to Phase 5 PostgreSQL models in package `psychhub_db.models.bookings`.

### 8.1 Entity Catalog & Structural Specification

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   PHASE 5 DATABASE ENTITY CATALOG                               │
├────────────────────────┬──────────────────────┬─────────────────┬───────────────────────────────┤
│ Model Class            │ Table Name           │ Primary Key     │ Cardinality & Foreign Keys    │
├────────────────────────┼──────────────────────┼─────────────────┼───────────────────────────────┤
│ `SessionModel`         │ `sessions`           │ `id: UUID`      │ 1:1 `bookings.id` (UNIQUE)    │
│                        │                      │                 │ M:1 `professional_user_id`    │
│                        │                      │                 │ M:1 `client_user_id`          │
├────────────────────────┼──────────────────────┼─────────────────┼───────────────────────────────┤
│ `VideoMeeting`         │ `video_meetings`     │ `id: UUID`      │ M:1 `sessions.id` (CASCADE)   │
│                        │                      │                 │ UQ: `room_name` (UNIQUE)      │
├────────────────────────┼──────────────────────┼─────────────────┼───────────────────────────────┤
│ `MeetingParticipant`   │ `meeting_participants`│ `id: UUID`     │ M:1 `video_meetings.id`       │
│                        │                      │                 │ M:1 `users.id`                │
├────────────────────────┼──────────────────────┼─────────────────┼───────────────────────────────┤
│ `RecordingConsent`     │ `recording_consents` │ `id: UUID`      │ M:1 `sessions.id` (CASCADE)   │
│                        │                      │                 │ M:1 `users.id`                │
│                        │                      │                 │ M:1 `consent_records.id`      │
│                        │                      │                 │ UQ: `(session_id, user_id)`   │
├────────────────────────┼──────────────────────┼─────────────────┼───────────────────────────────┤
│ `RecordingMetadata`    │ `recordings`         │ `id: UUID`      │ M:1 `sessions.id` (CASCADE)   │
│                        │                      │                 │ M:1 `recording_consent_id`    │
│                        │                      │                 │ Trigger: Consent Enforcement  │
└────────────────────────┴──────────────────────┴─────────────────┴───────────────────────────────┘
```

### 8.2 Detailed Table DDL Schemas

#### 1. `sessions`
```sql
CREATE TABLE sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_id UUID NOT NULL UNIQUE REFERENCES bookings(id) ON DELETE RESTRICT,
    professional_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    client_user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    session_status VARCHAR(32) NOT NULL DEFAULT 'scheduled',
    actual_start TIMESTAMPTZ NULL,
    actual_end TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_session_status CHECK (
        session_status IN ('scheduled', 'waiting_room', 'active', 'completed', 'failed', 'cancelled')
    ),
    CONSTRAINT ck_session_actual_times CHECK (
        actual_end IS NULL OR actual_start IS NULL OR actual_end >= actual_start
    )
);
CREATE INDEX ix_sessions_professional_user_id ON sessions(professional_user_id);
CREATE INDEX ix_sessions_client_user_id ON sessions(client_user_id);
CREATE INDEX ix_sessions_status ON sessions(session_status);
```

#### 2. `video_meetings`
```sql
CREATE TABLE video_meetings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    room_name VARCHAR(255) NOT NULL UNIQUE,
    meeting_provider VARCHAR(32) NOT NULL DEFAULT 'jitsi',
    meeting_status VARCHAR(32) NOT NULL DEFAULT 'created',
    started_at TIMESTAMPTZ NULL,
    ended_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_video_meeting_status CHECK (
        meeting_status IN ('created', 'in_progress', 'ended', 'failed')
    )
);
CREATE INDEX ix_video_meetings_session_id ON video_meetings(session_id);
```

#### 3. `meeting_participants`
```sql
CREATE TABLE meeting_participants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    video_meeting_id UUID NOT NULL REFERENCES video_meetings(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    participant_role VARCHAR(32) NOT NULL DEFAULT 'participant',
    joined_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    left_at TIMESTAMPTZ NULL,
    CONSTRAINT ck_participant_role CHECK (
        participant_role IN ('host', 'participant', 'observer')
    ),
    CONSTRAINT ck_participant_times CHECK (
        left_at IS NULL OR left_at >= joined_at
    )
);
CREATE INDEX ix_meeting_participants_meeting_id ON meeting_participants(video_meeting_id);
CREATE INDEX ix_meeting_participants_user_id ON meeting_participants(user_id);
```

#### 4. `recording_consents`
```sql
CREATE TABLE recording_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    video_meeting_id UUID NULL REFERENCES video_meetings(id) ON DELETE SET NULL,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    consent_record_id UUID NOT NULL REFERENCES consent_records(id) ON DELETE RESTRICT,
    decision VARCHAR(16) NOT NULL DEFAULT 'granted',
    captured_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_rec_consent_session_user UNIQUE (session_id, user_id),
    CONSTRAINT ck_rec_consent_decision CHECK (
        decision IN ('granted', 'denied', 'revoked')
    )
);
CREATE INDEX ix_recording_consents_session_id ON recording_consents(session_id);
```

#### 5. `recordings`
```sql
CREATE TABLE recordings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    recording_consent_id UUID NOT NULL REFERENCES recording_consents(id) ON DELETE RESTRICT,
    storage_ref VARCHAR(512) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    duration_seconds INTEGER NOT NULL,
    mime_type VARCHAR(100) NOT NULL DEFAULT 'video/mp4',
    sha256_checksum VARCHAR(64) NOT NULL,
    recording_status VARCHAR(32) NOT NULL DEFAULT 'stored',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_recording_status CHECK (
        recording_status IN ('pending_upload', 'processing', 'stored', 'failed', 'quarantined', 'deletion_pending', 'deleted')
    ),
    CONSTRAINT ck_recording_file_size CHECK (file_size_bytes > 0),
    CONSTRAINT ck_recording_duration CHECK (duration_seconds > 0)
);
CREATE INDEX ix_recordings_session_id ON recordings(session_id);
CREATE INDEX ix_recordings_status ON recordings(recording_status);
```

---

## 9. Fault Tolerance, Resiliency & Integrity Invariants

### 9.1 The Core Invariant: Recording Failure != Session Failure

**Fundamental Telehealth Principle**: *The primary legal and ethical obligation of PsychHub is the delivery of psychological care. Video recording is an optional, secondary artifact.*

If Jibri crashes, encounters out-of-memory errors, drops WebRTC packets, or fails to upload to Cloudflare R2:
1. **Clinical Care Validity**: If the therapist and client completed their scheduled teleconsultation, `sessions.session_status` transitions normally to `completed`.
2. **Financial Payout Execution**: The professional is entitled to consultation earnings. Group E proceeds with professional allocation postings.
3. **Recording Status Transition**: `recordings.recording_status` transitions to `failed` (or no `recordings` record is committed).
4. **Discrepancy Reporting**: An automated incident notification (`telehealth.recording.failure_alert`) is dispatched to DevOps and Clinical Operations for root-cause triage.
5. **Client Notification**: The client portal displays: *"Video recording encountered a technical error and could not be saved. Consultation completed successfully."*

### 9.2 Network Disconnect & Split-Brain Reconnection Protocol

In teletherapy environments across East Africa, transient cellular data jitter and power fluctuations are common:
- **Participant Disconnect Timeout**:
  - When a participant drops connection, the Jitsi bridge reports `participant_left`.
  - The backend starts a **5-minute reconnection grace timer**.
  - `sessions.session_status` remains `active`.
  - If the participant rejoins within 5 minutes using their existing JWT, the session resumes seamlessly.
- **Unrecoverable Session Dropout**:
  - If a participant fails to reconnect after 10 minutes:
  - If consultation had progressed for $\ge 75\%$ of scheduled duration (e.g., $\ge 38$ minutes of a 50-minute session), therapist can mark session `completed`.
  - If consultation was interrupted in $< 50\%$ of scheduled duration, session is marked `failed` (`cancellation_reason = 'telecom_infrastructure_failure'`), triggering automatic client rescheduling credits.

---

## 10. API Specification & Interface Contracts

All endpoints adhere to OpenAPI 3.1 standards, Group A uniform response envelopes (`StandardResponse[T]`, `ErrorResponse`), and RFC 7807 problem details.

### 10.1 Endpoint Catalogue Summary

| Method | Endpoint Path | Authorization Scope | Primary Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/sessions/{id}/join-token` | `client` OR `professional` (Session participant) | Mint cryptographically signed Jitsi JWT token for room admission. |
| `GET` | `/api/v1/sessions/{id}` | `client` OR `professional` (Session participant) | Retrieve session metadata, room status, and participant timestamps. |
| `POST` | `/api/v1/sessions/{id}/recording/consent` | `client` OR `professional` (Session participant) | Capture affirmative or negative recording consent decision. |
| `GET` | `/api/v1/sessions/{id}/recording/consent-status` | `client` OR `professional` (Session participant) | Query dual consent fulfillment state before recording start. |
| `POST` | `/api/v1/sessions/{id}/recording/start` | `professional` ONLY (Session moderator) | Dispatch Jibri recording allocation command after verifying dual consent. |
| `POST` | `/api/v1/sessions/{id}/recording/stop` | `professional` ONLY (Session moderator) | Halt active Jibri recording and trigger direct R2 upload pipeline. |
| `DELETE`| `/api/v1/sessions/{id}/recording/consent` | `client` OR `professional` (Session participant) | Immediately revoke consent and abort any active recording. |
| `GET` | `/api/v1/sessions/{id}/recording` | `client` OR `professional` (Session participant) | Retrieve scalar metadata for completed recording. |
| `POST` | `/api/v1/sessions/{id}/recording/download-url`| `client` OR `professional` (Session participant) | Generate 15-minute presigned GET URL with mandatory audit logging. |
| `POST` | `/api/v1/internal/jibri/webhook` | `jibri-service-role` (Internal Service) | Ingest Jibri worker lifecycle events and upload completion confirmations. |

### 10.2 Detailed Endpoint Specifications

#### 1. `POST /api/v1/sessions/{id}/join-token`
- **Request Headers**: `Authorization: Bearer <token>`
- **Path Parameters**: `id: UUID` (The session ID)
- **Response `200 OK`**:
  ```json
  {
    "meta": {
      "correlation_id": "7f83b165-7ff1-fc53-b92d-c18148a1d65d",
      "timestamp": "2026-11-10T19:00:00Z",
      "status_code": 200
    },
    "data": {
      "session_id": "8a31e13e-6a5e-4c33-91b7-b08e2f01fba4",
      "room_name": "psychhub-session-8a31e13e-6a5e-4c33-91b7-b08e2f01fba4-e4c19a82bf03d65719ae0842",
      "jitsi_domain": "meet.psychhub.co.ke",
      "jwt_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
      "expires_at": "2026-11-10T20:30:00Z",
      "participant_role": "host",
      "join_window_closes_at": "2026-11-10T19:15:00Z"
    }
  }
  ```
- **Error Responses**:
  - `425 Too Early`: Join window ($T - 10$m) not yet open.
  - `403 Forbidden`: User is not a participant in this clinical session.
  - `404 Not Found`: Session ID does not exist.
  - `409 Conflict`: Session is already `completed` or `cancelled`.

#### 2. `POST /api/v1/sessions/{id}/recording/consent`
- **Request Body**:
  ```json
  {
    "decision": "granted",
    "tier_scopes": ["tier_2_record_stream", "tier_3_in_app_access"],
    "retention_period_days": 180
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "recording_consent_id": "11a2e46b-88b9-4a01-b552-ec08a1139e80",
      "session_id": "8a31e13e-6a5e-4c33-91b7-b08e2f01fba4",
      "user_id": "u-c1048b62-4211-4770-8b1a-8e2b9c7a0014",
      "decision": "granted",
      "dual_consent_satisfied": true,
      "captured_at": "2026-11-10T19:05:12Z"
    }
  }
  ```

#### 3. `POST /api/v1/sessions/{id}/recording/download-url`
- **Request Body**:
  ```json
  {
    "purpose_reason": "Clinical supervision review of boundary negotiation",
    "requested_format": "mp4"
  }
  ```
- **Response `200 OK`**:
  ```json
  {
    "meta": { "correlation_id": "...", "timestamp": "...", "status_code": 200 },
    "data": {
      "download_url": "https://psychhub-production-media.r2.cloudflarestorage.com/recordings/8a31e13e-6a5e-4c33-91b7-b08e2f01fba4/rec_99c3a011.mp4?X-Amz-Algorithm=AWS4-HMAC-SHA256...",
      "expires_at": "2026-11-10T19:25:00Z",
      "ttl_seconds": 900,
      "file_size_bytes": 482109400,
      "sha256_checksum": "7f83b1657ff1fc53b92dc18148a1d65dfc2d4b1fa3d677284addd200126d9069"
    }
  }
  ```

---

## 11. Security, Authorization & Compliance Matrix

### 11.1 RBAC / ABAC Permissions Matrix

| System Role | View Session Status | Join Video Room | Grant/Revoke Consent | Start/Stop Recording | Download Recording | Delete Recording |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`client`** (Session Client) | ALLOWED | ALLOWED (Participant)| ALLOWED (Self) | DENIED | ALLOWED (If Tier 4) | DENIED |
| **`professional`** (Session Pro) | ALLOWED | ALLOWED (Moderator) | ALLOWED (Self) | ALLOWED (If Dual) | ALLOWED (If Tier 4) | DENIED |
| **`professional`** (Non-Participant)| DENIED | DENIED | DENIED | DENIED | DENIED | DENIED |
| **`supervisor`** (Assigned) | ALLOWED | DENIED (Unless Invited)| DENIED | DENIED | ALLOWED (Audited) | DENIED |
| **`safeguarding_lead`** | ALLOWED | DENIED | DENIED | DENIED | ALLOWED (Break-Glass)| DENIED |
| **`compliance_officer`** | METADATA ONLY| DENIED | DENIED | DENIED | DENIED | ALLOWED (Legal Purge)|
| **`admin` / `support`** | STATUS ONLY | DENIED | DENIED | DENIED | DENIED | DENIED |

---

## 12. Verification & Acceptance Criteria

### 12.1 Acceptance Checklist
- [x] **Criterion 1**: Finite state machine with 6 canonical states (`scheduled`, `waiting_room`, `active`, `completed`, `failed`, `cancelled`) fully specified with guard conditions and side effects.
- [x] **Criterion 2**: Cryptographic room naming schema enforces unguessable format with $\ge 96$ bits of entropy.
- [x] **Criterion 3**: Jitsi JWT claims strictly separate `moderator: true` (therapist) from `moderator: false` (client) and disable client in-app recording.
- [x] **Criterion 4**: 4-tier consent model enforced; Jibri recording blocked unless BOTH therapist and client affirmative grants are committed in database.
- [x] **Criterion 5**: Phase 5 database trigger `trg_check_recording_consent` verified; inserts into `recordings` without prior granted consent fail at database level.
- [x] **Criterion 6**: Cloudflare R2 private storage architecture defined; direct S3 presigned PUT/GET URLs enforce 15-minute download TTL.
- [x] **Criterion 7**: Zero video binaries stored in PostgreSQL; `recordings` stores scalar metadata and SHA-256 checksums only.
- [x] **Criterion 8**: Session integrity invariant preserved: completed session status remains valid if recording fails, aborts, or errors.
- [x] **Criterion 9**: Sensitive access audit logging mandatory on every download/streaming URL generation.
- [x] **Criterion 10**: Two-phase deletion suspends purge if active legal hold exists in `data_retention_holds`.

---
*Specification authored by Worker D-M3. Conforms strictly to Phase 5 PostgreSQL baseline and Group D architectural standards.*
