# PsychHub Phase 6 Engineering Specification
## Workstream: BE-WS13 — Communication & Operational Shared Services

**Document Identifier**: `PSYCHHUB-SPEC-BE-WS13`  
**Version**: `1.0.0`  
**Classification**: Engineering Specification — Wave 1 Group F Deliverable 02  
**Owning Group**: Group F (Platform Administration, Moderation, Safeguarding & Operational Shared Services)  
**Lead Author**: Agent F_WORKER_M2 (Specialist Engineering Drafter for Communication & Operational Shared Services)  
**Governing Baselines**: Phase 5 Database Engineering Baseline (`psychhub-db` v0.1.0, Alembic migration `031e6e8c762e_initial_schema.py`), Phase 6 Master Plan v1.0, Kenya Data Protection Act 2019  
**Target Release**: Phase 6 Wave 1  
**Status**: APPROVED & IMPLEMENTATION-READY  

---

## 1. Executive Summary & Document Control

### 1.1 Executive Summary
This document establishes the authoritative engineering specification for **BE-WS13: Communication & Operational Shared Services** within the PsychHub digital mental wellness platform. BE-WS13 is the central orchestration engine for all platform notifications, operational broadcast announcements, transactional email/SMS workflows, template versioning, recipient resolution, and user delivery preference enforcement.

Group F possesses domain-facing authority over communication workflows, template rendering, and delivery state tracking. Foundation infrastructure—including Celery/ARQ/Redis worker process management, message broker topologies, and base CloudEvents serialization—is governed exclusively by Group A (BE-WS01). This specification strictly enforces zero-duplication of Group A responsibilities, adheres to the Phase 5 PostgreSQL schema freeze without unauthorized schema mutations, and guarantees full compliance with the Kenya Data Protection Act (DPA) 2019 regarding consent, marketing opt-ins, and mandatory non-opt-outable security/financial communications.

### 1.2 Document Revision History
| Version | Date | Author | Description of Changes |
|---|---|---|---|
| 0.1.0 | 2026-11-10 | Agent F_SPEC_COMM | Initial specification mining report and schema extraction |
| 1.0.0 | 2026-11-10 | Agent F_WORKER_M2 | Comprehensive engineering specification, state machine, retry mathematics, and Group A boundary contracts |

---

## 2. Objectives and Workstream Scope

### 2.1 Primary Objectives
1. **Multi-Channel Orchestration**: Provide a unified, decoupled delivery pipeline across `in_app`, `email`, `sms`, and `push` channels conforming to database constraints.
2. **Template Governance & Non-Repudiation**: Enforce strict Jinja2 template versioning (`notification_templates`, `notification_template_versions`), variable validation, and snapshot storage in `notifications` guaranteeing historical integrity.
3. **Resilient Delivery Lifecycle**: Implement an asynchronous delivery state machine (`PENDING` -> `QUEUED` -> `SENDING` -> `DELIVERED` / `FAILED` / `RETRIED` / `SUPPRESSED`) mapped to Phase 5 database check constraints.
4. **Jittered Exponential Backoff & DLQ**: Provide mathematical retry scheduling with full random jitter preventing gateway thundering herds, with terminal failure isolation to a Redis Dead-Letter Queue (DLQ).
5. **DPA 2019 Regulatory Compliance**: Implement fine-grained user preference management that guarantees mandatory delivery of security, clinical safeguarding, and financial transaction alerts while requiring affirmative opt-in for direct marketing.
6. **Provider-Agnostic Telemetry Ingestion**: Securely ingest third-party delivery, bounce, and spam complaint webhooks via signed HMAC-SHA256 endpoints without hard-coding proprietary external vendor SDKs.

### 2.2 Workstream Scope Matrix
| Functional Area | In Scope (Group F) | Out of Scope (Delegated to Other Groups) |
|---|---|---|
| **Background Processing** | Definition of notification task payloads, queue routing priorities, and retry policies. | Background worker daemon deployment, Celery/ARQ broker connection pools, Redis cluster infrastructure (Group A). |
| **Templates** | Template CRUD, Jinja2 compilation, schema validation, multi-channel rendering, immutable versioning. | Visual design of brand email marketing templates (Frontend / Marketing). |
| **Notification Routing** | Audience resolution, channel selection, user preference checks, quiet-hour calculation. | Core identity authentication and password hashing algorithms (Group B). |
| **Delivery Tracking** | Delivery state machine transitions, attempt logging in `notification_deliveries`, webhook correlation. | Core payment gateway integration and M-Pesa Daraja callback processing (Group E). |
| **In-App Inbox** | In-app notification API (`/api/v1/notifications`), unread counters, cursor pagination, read status mutations. | Frontend UI component styling and WebSocket client implementations (Frontend). |
| **Operational Broadcasts** | Platform announcement scheduling, audience targeting (`all`, `clients`, `professionals`, `staff`). | Web server reverse proxy and CDN caching rules (Group A / DevOps). |

---

## 3. Architectural Boundaries & Division of Responsibility

### 3.1 Group A vs. Group F Responsibility Boundary
To maintain modular monolith boundaries and avoid architectural overlap, the responsibility boundary between Group A (Foundation & Shared Infrastructure) and Group F (Operational Shared Services) is defined in the table below:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                FastAPI HTTP Gateway                                    │
│                              (Group A Foundation Router)                               │
└──────────────────────────────────────────┬─────────────────────────────────────────────┘
                                           │
                    ┌──────────────────────┴──────────────────────┐
                    │                                             │
                    ▼                                             ▼
┌───────────────────────────────────────┐     ┌──────────────────────────────────────────┐
│      Group A: Infrastructure          │     │        Group F: Domain Communications    │
│  - Celery / ARQ Worker Engine         │     │  - Notification Catalogue (21 Events)    │
│  - Redis Connection Pool & Brokers    │     │  - Jinja2 Template Compiler & Versioning │
│  - Base CloudEvents Envelope Parsing  │◄────┤  - Audience Resolution Engine            │
│  - Structured JSON Logging & Tracing  │     │  - User Preferences & Quiet Hours (DPA)  │
│  - Secret Management (Vault / .env)   │     │  - Delivery State Machine & DLQ Router   │
└───────────────────────────────────────┘     └──────────────────────────────────────────┘
```

| Component Dimension | Group A Ownership (BE-WS01 / BE-WS13 Foundation) | Group F Ownership (BE-WS13 Operational Shared Services) |
|---|---|---|
| **Worker Infrastructure** | Daemon initialization, worker process pool sizing, concurrency configuration, Redis client factories. | Task payload definitions, task dispatch triggers, task handler logic. |
| **Queuing Infrastructure** | Redis broker health checks, broker failover, global connection pooling. | Queue routing logic (`critical`, `default`, `bulk`), priority mapping. |
| **Event Serialization** | Base CloudEvents 1.0 envelope definition, JSON schema validation middleware. | Domain event listener registration, event-to-notification payload transformation. |
| **Provider Secrets** | Environment secret injection, `.env` validation, KMS decryption. | Provider client protocol abstraction, HTTP request construction, webhook HMAC verification. |
| **Logging & Metrics** | OpenTelemetry tracer setup, Prometheus exporter setup, root log handlers. | Metric emission (`notification_sent_total`, `notification_bounce_total`), audit logging. |

### 3.2 Provider Selection Mandate
In strict accordance with the Group F Mandate and Phase 6 Master Plan:
1. **No Proprietary Vendor Lock-In**: Group F does not hard-code proprietary communication vendors (e.g., SendGrid, Africa's Talking, Twilio, Postmark, AWS SES, Firebase).
2. **Provider-Agnostic Interface**: All outbound communication is routed through a standard asynchronous Python `Protocol` interface (`CommunicationProviderClient`). 
3. **Wave 1 Mock / Test Transports**: In Wave 1 development and testing, an in-memory test provider (`InMemoryNotificationTransport`) is used to verify end-to-end task flows without requiring live telecom credentials.

---

## 4. Database Architecture & Phase 5 Entity Mapping

### 4.1 Phase 5 Database Baseline Traceability
The operational communication subsystem maps directly to the authoritative Phase 5 database models defined in `psychhub_db.models.administration` and migrated via Alembic migration `031e6e8c762e_initial_schema.py`. No new tables are created during Wave 1.

```
┌────────────────────────────────────────────────────────┐
│                notification_templates                  │
├────────────────────────────────────────────────────────┤
│ id: UUID (PK)                                          │
│ template_code: VARCHAR(64) (UQ)                        │
│ name: VARCHAR(128)                                     │
│ category: VARCHAR(32)                                  │
│ subject_template: VARCHAR(256)                         │
│ body_template: TEXT                                    │
│ default_channels: VARCHAR(128)                         │
│ is_active: BOOLEAN                                     │
│ created_at: TIMESTAMPTZ                                │
└───────────┬────────────────────────────────────────────┘
            │ 1:N
            ├────────────────────────────────────────────┐
            ▼                                            ▼
┌──────────────────────────────────────┐   ┌─────────────────────────────────────────────┐
│    notification_template_versions    │   │                notifications                │
├──────────────────────────────────────┤   ├─────────────────────────────────────────────┤
│ id: UUID (PK)                        │   │ id: UUID (PK)                               │
│ template_id: UUID (FK, CASCADE)      │   │ user_id: UUID (FK -> users.id, CASCADE)     │
│ version_number: INTEGER              │   │ template_id: UUID (FK, NULL)                │
│ subject_template: VARCHAR(256)       │   │ notification_type: VARCHAR(64)              │
│ body_template: TEXT                  │   │ title: VARCHAR(256)                         │
│ created_at: TIMESTAMPTZ              │   │ body: TEXT                                  │
│ UQ: (template_id, version_number)    │   │ action_url: VARCHAR(512) (NULL)             │
└──────────────────────────────────────┘   │ is_read: BOOLEAN                            │
                                           │ read_at: TIMESTAMPTZ (NULL)                 │
                                           │ created_at: TIMESTAMPTZ                     │
                                           │ IX: (user_id, is_read)                      │
                                           │ IX: (user_id, created_at)                   │
                                           └──────────────────────┬──────────────────────┘
                                                                  │ 1:N
                                                                  ▼
                                           ┌─────────────────────────────────────────────┐
                                           │           notification_deliveries           │
                                           ├─────────────────────────────────────────────┤
                                           │ id: UUID (PK)                               │
                                           │ notification_id: UUID (FK, CASCADE)         │
                                           │ channel: VARCHAR(16)                        │
                                           │   CK: in ('in_app','email','sms','push')    │
                                           │ delivery_status: VARCHAR(32)                │
                                           │   CK: in ('pending','sent','delivered',     │
                                           │           'failed','bounced')               │
                                           │ provider_reference: VARCHAR(128) (NULL)     │
                                           │ error_details: TEXT (NULL)                  │
                                           │ attempted_at: TIMESTAMPTZ (NULL)            │
                                           │ delivered_at: TIMESTAMPTZ (NULL)            │
                                           │ created_at: TIMESTAMPTZ                     │
                                           └─────────────────────────────────────────────┘
```

### 4.2 Entity Field Definitions & Constraints

#### 1. `notification_templates` (Table: `notification_templates`)
- **Primary Key**: `id` (`UUID`, default `uuid.uuid4`).
- **Unique Identifier**: `template_code` (`VARCHAR(64)`, Unique constraint `uq_notification_templates_template_code`). Alphanumeric with underscores (e.g., `booking_confirmed`, `auth_password_reset`).
- **Descriptive Name**: `name` (`VARCHAR(128)`, non-null). Human-readable label for operational staff.
- **Category**: `category` (`VARCHAR(32)`, non-null). Categorical partition: `'security'`, `'clinical'`, `'financial'`, `'administrative'`, `'operational'`, `'marketing'`.
- **Subject Template**: `subject_template` (`VARCHAR(256)`, non-null). Jinja2 template string used for email subjects, push notification headers, and in-app alert titles.
- **Body Template**: `body_template` (`TEXT`, non-null). Jinja2 template string for message content. Supports Markdown and HTML formatting for email; plaintext for SMS.
- **Default Channels**: `default_channels` (`VARCHAR(128)`, default `'in_app'`, non-null). Comma-separated list of active channels (e.g., `'in_app,email,sms'`).
- **Active Flag**: `is_active` (`BOOLEAN`, default `True`, non-null). Inactive templates cannot be dispatched.
- **Timestamp**: `created_at` (`TIMESTAMPTZ`, default UTC `now()`).
- **Relationships**:
  - `versions`: One-to-Many with `NotificationTemplateVersion` (`cascade="all, delete-orphan"`).
  - `notifications`: One-to-Many with `Notification`.

#### 2. `notification_template_versions` (Table: `notification_template_versions`)
- **Primary Key**: `id` (`UUID`, default `uuid.uuid4`).
- **Foreign Key**: `template_id` (`UUID`, references `notification_templates.id`, `ondelete="CASCADE"`).
- **Version Number**: `version_number` (`INTEGER`, non-null). Monotonically increasing sequence starting at `1`.
- **Subject Snapshot**: `subject_template` (`VARCHAR(256)`, non-null).
- **Body Snapshot**: `body_template` (`TEXT`, non-null).
- **Timestamp**: `created_at` (`TIMESTAMPTZ`, default UTC `now()`).
- **Unique Constraint**: `uq_notif_tpl_version` on `("template_id", "version_number")`.

#### 3. `notifications` (Table: `notifications`)
- **Primary Key**: `id` (`UUID`, default `uuid.uuid4`).
- **Foreign Key (Recipient)**: `user_id` (`UUID`, references `users.id`, `ondelete="CASCADE"`, non-null).
- **Foreign Key (Template)**: `template_id` (`UUID`, references `notification_templates.id`, nullable=True). Nullable to support ad-hoc or direct administrative communications.
- **Type**: `notification_type` (`VARCHAR(64)`, non-null). Corresponds to the triggering business event code.
- **Rendered Title**: `title` (`VARCHAR(256)`, non-null). Frozen text post-Jinja2 compilation.
- **Rendered Content**: `body` (`TEXT`, non-null). Frozen rendered text post-compilation.
- **Action URL**: `action_url` (`VARCHAR(512)`, nullable=True). Deep link destination or web URL for client navigation.
- **Read Tracking**: `is_read` (`BOOLEAN`, default `False`), `read_at` (`TIMESTAMPTZ`, nullable=True).
- **Timestamp**: `created_at` (`TIMESTAMPTZ`, default UTC `now()`).
- **Indexes**:
  - `ix_notifications_user_read` on `("user_id", "is_read")`: Optimizes unread count queries (`SELECT COUNT(*) WHERE user_id = :u AND is_read = false`).
  - `ix_notifications_user_created` on `("user_id", "created_at")`: Optimizes reverse-chronological inbox listing.
- **Relationships**:
  - `deliveries`: One-to-Many with `NotificationDelivery` (`cascade="all, delete-orphan"`).

#### 4. `notification_deliveries` (Table: `notification_deliveries`)
- **Primary Key**: `id` (`UUID`, default `uuid.uuid4`).
- **Foreign Key**: `notification_id` (`UUID`, references `notifications.id`, `ondelete="CASCADE"`).
- **Channel**: `channel` (`VARCHAR(16)`, non-null).
  - Check Constraint: `ck_delivery_channel` (`channel IN ('in_app', 'email', 'sms', 'push')`).
- **Delivery Status**: `delivery_status` (`VARCHAR(32)`, default `'pending'`, non-null).
  - Check Constraint: `ck_delivery_status` (`delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')`).
- **Provider Reference**: `provider_reference` (`VARCHAR(128)`, nullable=True). External transmission handle (e.g., SendGrid message ID, Twilio Message SID, Africa's Talking message ID).
- **Error Details**: `error_details` (`TEXT`, nullable=True). Full diagnostics, bounce codes, or exception summaries.
- **Attempt Timestamp**: `attempted_at` (`TIMESTAMPTZ`, nullable=True). Timestamp of the most recent gateway transmission attempt.
- **Delivery Timestamp**: `delivered_at` (`TIMESTAMPTZ`, nullable=True). Timestamp when successful delivery was confirmed via gateway ack or webhook callback.
- **Timestamp**: `created_at` (`TIMESTAMPTZ`, default UTC `now()`).

### 4.3 Resolution of Schema Realities & Discrepancies
1. **Absence of `notification_attempts` Table**: The Phase 5 database does not feature a separate attempt table. Attempt metadata is captured directly on `notification_deliveries` via `attempted_at`, `provider_reference`, and `error_details`. For full retry logging without schema changes, retry attempt increments and prior error summaries are logged in the worker runtime and appended into `error_details` (e.g., `[Attempt 1: 504 Gateway Timeout] [Attempt 2: 200 OK]`).
2. **Absence of `communication_providers` Table**: Communication providers are not stored in the database. Instead, providers are managed via environment configuration and Group A secret management, registered dynamically through a provider registry pattern in application code.
3. **Absence of `user_notification_preferences` Table**: Phase 5 schema contains no dedicated preference table. In Wave 1, preference states are backed by Redis keys (`psychhub:user:preferences:{user_id}`) initialized with default platform rules. A formal schema definition for Phase 6 Wave 2 is provided in Section 8.
4. **Row-Level Security (RLS) Scoping**: The script `apply_rls.py` leaves `notifications` and `notification_deliveries` without PostgreSQL RLS policies. Application routers must strictly enforce recipient boundaries: `WHERE notifications.user_id = current_authenticated_user.id`.

---

## 5. Multi-Channel Notification Architecture & Engine

### 5.1 End-to-End Processing Workflow
The notification pipeline operates through four discrete decoupled phases:

```
[Business Domain Event]
         │
         ▼
[Phase 1: Ingestion & Resolution]
  ├─ Lookup NotificationTemplate by template_code
  ├─ Resolve Recipient Profile (User, Email, Phone, Timezone)
  ├─ Evaluate User Channel Preferences & Quiet Hours (Kenya DPA 2019)
  └─ Sanitize Context Data (Redact sensitive clinical/safeguarding notes)
         │
         ▼
[Phase 2: Compilation & DB Staging]
  ├─ Jinja2 Render: Title & Body
  ├─ DB Transaction:
  │    ├─ INSERT INTO notifications (...)
  │    └─ INSERT INTO notification_deliveries (for each active channel, status='pending')
  └─ COMMIT
         │
         ▼
[Phase 3: Asynchronous Fan-Out]
  ├─ For in_app: UPDATE status='delivered', delivered_at=now() [Sync / Immediate]
  └─ For external (email, sms, push):
       └─ Publish Task to Redis Queue (critical, default, or bulk)
         │
         ▼
[Phase 4: Worker Dispatch & Telemetry]
  ├─ Background Worker pops task
  ├─ UPDATE notification_deliveries SET delivery_status='sent', attempted_at=now()
  ├─ Execute Gateway Transport via CommunicationProviderClient
  ├─ On Sync Success: Await webhook or mark 'delivered'
  ├─ On Transient Error: Schedule Jittered Exponential Backoff Retry
  └─ On Terminal Error / Exhaustion: Mark 'failed', Route to DLQ
```

### 5.2 Template Compilation & Jinja2 Security Sandboxing
All template rendering is executed within a hardened Jinja2 sandbox environment:
1. **Sandboxed Environment**: `jinja2.sandbox.SandboxedEnvironment` is utilized to restrict execution. Custom attribute access, private attributes (`_`), and Python builtin access (`__import__`, `eval`, `exec`) are strictly prohibited.
2. **Strict Undefined**: `jinja2.StrictUndefined` is enforced during compilation. If a template variable required by the schema is missing in the payload, rendering aborts immediately with a `TemplateVariableMissingError`, preventing malformed notifications with blank fields.
3. **Template Versioning Rule**: When an administrator updates a template's `subject_template` or `body_template`, the service layer executes an atomic transaction that:
   - Queries `MAX(version_number)` for the template.
   - Inserts a new row into `notification_template_versions` with `version_number = MAX + 1`.
   - Updates `notification_templates.subject_template`, `notification_templates.body_template`, and `notification_templates.name`.
4. **Historical Immutability**: The rendered strings are permanently stored in `notifications.title` and `notifications.body`. Subsequent template updates never alter historical notifications.

### 5.3 In-App Notification Inbox Specification
1. **Unread Counter Optimization**: Unread notification counts are resolved via indexed query:
   ```sql
   SELECT COUNT(*) 
   FROM notifications 
   WHERE user_id = :current_user_id AND is_read = FALSE;
   ```
   To achieve sub-millisecond response times, the unread count is cached in Redis at `psychhub:notifications:unread_count:{user_id}` and invalidated on:
   - New in-app notification insertion (+1 increment).
   - Single notification read mutation (-1 decrement).
   - Mark-all-as-read mutation (reset to 0).
2. **Cursor-Based Pagination**: Due to high volume in user inboxes, notifications are queried using cursor pagination over `(created_at, id)`:
   ```sql
   SELECT id, notification_type, title, body, action_url, is_read, read_at, created_at
   FROM notifications
   WHERE user_id = :current_user_id
     AND (:cursor_created_at IS NULL OR created_at < :cursor_created_at)
   ORDER BY created_at DESC, id DESC
   LIMIT :limit;
   ```

---

## 6. Delivery Lifecycle State Machine

### 6.1 State Machine Visual Model

```mermaid
stateDiagram-v2
    [*] --> PENDING: Ingestion & Record Staged
    
    PENDING --> SUPPRESSED: User Opt-Out / Inactive Account
    SUPPRESSED --> [*]: DB Status: 'failed' (Reason Logged)
    
    PENDING --> QUEUED: Published to Redis Queue
    
    QUEUED --> SENDING: Worker Picks Up Task
    note right of SENDING: DB Status: 'sent'\nattempted_at = now()
    
    SENDING --> DELIVERED: Provider Sync Ack / Webhook Delivered
    note right of DELIVERED: DB Status: 'delivered'\ndelivered_at = now()
    DELIVERED --> [*]
    
    SENDING --> RETRIED: Transient Error (429, 5xx, Network)
    note right of RETRIED: attempts < max_retries\nCalculate Jitter Backoff\nDB Status: 'pending'
    RETRIED --> QUEUED: Re-enqueued after Backoff Delay
    
    SENDING --> FAILED: Terminal Error / Max Retries Exceeded
    note right of FAILED: DB Status: 'failed'\nerror_details captured\nRoute to DLQ
    FAILED --> [*]
    
    SENDING --> BOUNCED: Webhook: Hard Bounce / Spam Complaint
    note right of BOUNCED: DB Status: 'bounced'\nEmail added to suppression set
    BOUNCED --> [*]
```

### 6.2 Formal Transition Table & Database Mapping

| Source Runtime State | Triggering Event | Guard Condition | Target Runtime State | Database Status (`ck_delivery_status`) | Side Effects & Actions |
|---|---|---|---|---|---|
| `[INIT]` | Notification Requested | Template active, recipient resolved | `PENDING` | `'pending'` | Insert `Notification` & `NotificationDelivery` rows. |
| `PENDING` | Preference Check | Channel opted out OR account inactive | `SUPPRESSED` | `'failed'` | Set `error_details = 'SUPPRESSED: User channel opt-out or account inactive'`. Delivery skipped. |
| `PENDING` | In-App Direct Delivery | `channel == 'in_app'` | `DELIVERED` | `'delivered'` | Set `delivered_at = clock_timestamp()`. Cache unread badge count in Redis. |
| `PENDING` | Queue Dispatch | `channel != 'in_app'` AND not suppressed | `QUEUED` | `'pending'` | Enqueue task payload to designated Redis queue (`critical`, `default`, `bulk`). |
| `QUEUED` | Worker Task Pickup | Worker available | `SENDING` | `'sent'` | Set `attempted_at = clock_timestamp()`, increment attempt counter in worker context. |
| `SENDING` | Gateway Transport Success | Provider HTTP 200/202 with `message_id` | `DELIVERED` *(or awaiting webhook)* | `'sent'` / `'delivered'` | Set `provider_reference = message_id`. If provider confirms final delivery synchronously, set `'delivered'` and `delivered_at`. |
| `SENDING` | Transient Provider Failure | Network timeout, HTTP 429, 502, 503, 504 AND `attempts < max_retries` | `RETRIED` | `'pending'` | Calculate delay $\Delta t$. Schedule re-enqueue in Redis with delay. Append failure to `error_details`. |
| `SENDING` | Non-Retryable Error | HTTP 400, 401, 403, 404, or malformed address | `FAILED` | `'failed'` | Record error in `error_details`. Route payload to DLQ. Log alert to `audit_events`. |
| `SENDING` | Max Retries Exceeded | `attempts >= max_retries` | `FAILED` | `'failed'` | Record `error_details = 'Exceeded maximum retry limit'`. Route payload to DLQ. Emit Prometheus metric `notification_exhausted_total`. |
| `SENDING` / `SENT` | Inbound Webhook: Delivered | Signed webhook received matching `provider_reference` | `DELIVERED` | `'delivered'` | Set `delivered_at = webhook.timestamp`. |
| `SENDING` / `SENT` | Inbound Webhook: Hard Bounce | Recipient mailbox unavailable / invalid | `BOUNCED` | `'bounced'` | Set `error_details = webhook.reason`. Add recipient address to Redis suppression set. |

---

## 7. Retry Policy, Backoff Mathematics & Dead-Letter Queue (DLQ)

### 7.1 Mathematical Formulation of Jittered Exponential Backoff
To prevent thundering herd spikes against external communication gateways (e.g., telecom SMS aggregators or transactional email APIs) during regional network disruptions, retry intervals MUST follow truncated exponential backoff with full decorrelated uniform jitter:

$$\text{Delay}(a) = \min\left(T_{\text{max}}, T_{\text{base}} \times 2^{a} + \text{Uniform}(0, J)\right)$$

Where:
- $a \in \mathbb{N}_0$: The zero-indexed retry attempt number ($a = 0, 1, 2, \dots$).
- $T_{\text{base}}$: Base backoff constant, configured to **30 seconds**.
- $T_{\text{max}}$: Truncation ceiling, configured to **1800 seconds (30 minutes)**.
- $J$: Maximum random jitter upper bound, configured to **5.0 seconds**.
- $\text{Uniform}(0, J)$: Cryptographically secure pseudorandom float in $[0.0, 5.0)$.

#### Delay Progression Table
| Attempt ($a$) | Nominal Exponential ($30 \times 2^a$) | Random Jitter Range | Total Scheduled Delay ($\Delta t$) | Cumulative Elapsed Time |
|---|---|---|---|---|
| **0** (Immediate) | 0s | 0s | **0s** | 0s |
| **1** (First Retry) | $30 \times 2^0 = 30\text{s}$ | $+ [0.0\text{s}, 5.0\text{s}]$ | **30.0s – 35.0s** | ~32s |
| **2** (Second Retry) | $30 \times 2^1 = 60\text{s}$ | $+ [0.0\text{s}, 5.0\text{s}]$ | **60.0s – 65.0s** | ~95s (1.5 min) |
| **3** (Third Retry) | $30 \times 2^2 = 120\text{s}$ | $+ [0.0\text{s}, 5.0\text{s}]$ | **120.0s – 125.0s** | ~218s (3.6 min) |
| **4** (Fourth Retry)* | $30 \times 2^3 = 240\text{s}$ | $+ [0.0\text{s}, 5.0\text{s}]$ | **240.0s – 245.0s** | ~460s (7.7 min) |
| **5** (Fifth Retry)* | $30 \times 2^4 = 480\text{s}$ | $+ [0.0\text{s}, 5.0\text{s}]$ | **480.0s – 485.0s** | ~942s (15.7 min) |

*\*Note: Attempts 4 and 5 are enabled strictly for `CRITICAL` tier events (`security` and `clinical` safeguarding).*

### 7.2 Priority Tier Configuration Matrix
| Priority Tier | Event Categories | Base Backoff ($T_{\text{base}}$) | Max Retries | Max Window ($T_{\text{max}}$) | DLQ Routing |
|---|---|---|---|---|---|
| **CRITICAL** | `security`, `clinical` (safeguarding) | 15s | **5** | 1800s (30m) | Immediate Alert + DLQ |
| **HIGH** | `clinical` (bookings), `financial` (receipts) | 30s | **3** | 1800s (30m) | DLQ |
| **MEDIUM** | `administrative`, `operational` | 60s | **3** | 1800s (30m) | DLQ |
| **LOW** | `marketing` | 120s | **1** | 600s (10m) | Discard (No DLQ) |

### 7.3 Dead-Letter Queue (DLQ) Architecture
When a notification delivery exhausts all configured retries or encounters a non-retryable fatal error, it is permanently isolated from worker polling loops to prevent poison-pill queue blockages:
1. **DLQ Key**: Redis list / stream located at `psychhub:queue:notifications:dlq`.
2. **DLQ Message Envelope**:
   ```json
   {
     "dlq_id": "018f2d5e-7a9b-7341-9c3f-4e5a8f2b1d0a",
     "notification_id": "8b848c77-4b68-468a-a436-b6399a9a3b90",
     "delivery_id": "42e88a32-15f2-4bc4-b86d-3e8e2fa51c31",
     "channel": "sms",
     "recipient": "+254712345678",
     "failure_reason": "MAX_RETRIES_EXCEEDED",
     "attempt_count": 5,
     "last_error": "HTTP 504 Gateway Timeout from SMS Provider",
     "enqueued_at": "2026-11-10T15:30:00Z",
     "payload": {
       "title": "Urgent: Safeguarding Alert",
       "body": "Safeguarding case SG-982144 requires immediate attention."
     }
   }
   ```
3. **Operational Alarms**: Ingestion into `psychhub:queue:notifications:dlq` triggers an automated structured audit entry (`audit_events` with `action="notification.dlq_routed"`) and increments the Prometheus counter `notification_dlq_total{channel="sms"}`.
4. **Administrative Re-Drive**: Authorized platform operations engineers (`platform_admin`) can inspect DLQ entries via administrative API (`POST /api/v1/admin/notifications/dlq/redrive`) to re-dispatch resolved messages once provider connectivity is restored.

---

## 8. User Notification Preferences & Regulatory Compliance (Kenya DPA 2019)

### 8.1 Kenya Data Protection Act (DPA) 2019 Legal Requirements
PsychHub is subject to the statutory authority of the Office of the Data Protection Commissioner (ODPC) under the Kenya Data Protection Act, 2019:
1. **Section 37 (Direct Marketing)**: Direct electronic marketing communications (commercial promotion of paid programmes, webinars, general wellness courses) require prior affirmative consent (opt-in). Unsubscribe mechanisms must be provided free of charge in every marketing communication.
2. **Section 30 (Lawful Processing & Legitimate Interest)**: Transactional communications necessary for the performance of a contract (booking confirmations, billing receipts, account security alerts, clinical emergency notices) do not require marketing consent and cannot be opted out of.
3. **Data Minimization (Section 3)**: Electronic notifications (SMS, push, unencrypted emails) must not disclose unnecessary clinical diagnosis details or therapy notes.

### 8.2 Mandatory Non-Opt-Outable Rules Engine
The notification preference engine evaluates every outgoing notification before enqueueing delivery records:

```
                  [ Outgoing Notification Event ]
                                │
                                ▼
         Is Event Category 'security' OR 'financial_receipt'
                     OR 'safeguarding'?
                                │
               ┌────────────────┴────────────────┐
               ▼                                 ▼
             YES                                NO
       (MANDATORY)                         (OPTIONAL)
  ┌───────────────────────────┐      ┌─────────────────────────────┐
  │ BYPASS ALL PREFERENCE     │      │ Evaluate User Preferences:  │
  │ TOGGLES & QUIET HOURS.    │      │ - Is Channel Active?        │
  │ Dispatch on all default   │      │ - Is Category Opted In?     │
  │ channels (in_app, email,  │      │ - Are Quiet Hours Active?   │
  │ sms) unconditionally.     │      └──────────────┬──────────────┘
  └───────────────────────────┘                     │
                                         ┌──────────┴──────────┐
                                         ▼                     ▼
                                     PERMITTED             SUPPRESSED
                                 ┌───────────────┐     ┌───────────────┐
                                 │ Enqueue to    │     │ Mark 'failed' │
                                 │ Redis Worker  │     │ in DB         │
                                 └───────────────┘     └───────────────┘
```

1. **Mandatory Events (Strictly Locked)**:
   - `auth_password_reset`, `auth_mfa_code`, `auth_new_login_alert`, `account_locked_alert`.
   - `payment_receipt`, `payout_failed`.
   - `safeguarding_alert`.
   - `moderation_warning`.
   *Action*: Dispatched across all designated channels. Any user request to disable these channels is rejected by the API with HTTP 422 Unprocessable Entity.
2. **Service Transactional Events (Channel Toggles Permitted)**:
   - `session_reminder_24h`, `session_reminder_1h`, `subscription_renewed`, `support_ticket_reply`.
   *Action*: User may toggle specific channels (e.g., disable SMS in favor of email/in_app), provided at least one delivery channel (`in_app` or `email`) remains active.
3. **Marketing Events (Explicit Opt-In Required)**:
   - `programme_recommendation`, `monthly_wellness_newsletter`.
   *Action*: Default state is strictly `FALSE` (opted out). Requires affirmative toggle by user. SMS and push marketing are permanently disabled unless explicit multi-factor consent is recorded.

### 8.3 Quiet Hours Enforcement
1. **Window Definition**: Configurable per user in local time (default: `22:00` to `07:00` East Africa Time / UTC+3).
2. **Behavior during Quiet Hours**:
   - `CRITICAL` / `HIGH` priority alerts (security, emergency safeguarding, session starting in 1h): **Bypass quiet hours** immediately.
   - `MEDIUM` / `LOW` priority alerts (marketing, newsletter, administrative updates): Worker calculates delay until quiet hours end in the user's localized timezone (`user_profiles.timezone`) and reschedules execution.

### 8.4 Phase 6 Wave 2 Database Migration Specification
To satisfy Wave 1 schema freeze while preparing for Wave 2 implementation, the formal DDL for `user_notification_preferences` is cataloged below:

```sql
-- Phase 6 Wave 2 Planned Migration
CREATE TABLE user_notification_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    sms_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    push_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    marketing_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
    quiet_hours_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    quiet_hours_start TIME WITHOUT TIME ZONE DEFAULT '22:00',
    quiet_hours_end TIME WITHOUT TIME ZONE DEFAULT '07:00',
    category_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_user_notification_preferences_user UNIQUE (user_id)
);

CREATE INDEX ix_user_notif_prefs_user ON user_notification_preferences(user_id);
```

---

## 9. Transactional Email, SMS & Push Provider Abstraction

### 9.1 Asynchronous Provider Client Protocol
All outbound messaging gateways adhere to the Python `Protocol` abstraction:

```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class CommunicationProviderClient(Protocol):
    """Provider-agnostic interface for third-party communication gateways."""

    async def send_email(
        self,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        headers: dict[str, str],
        tags: list[str]
    ) -> str:
        """
        Sends transactional email. Returns external provider_reference (message_id).
        Raises: ProviderTransientError, ProviderFatalError.
        """
        ...

    async def send_sms(
        self,
        phone_number: str,
        message: str,
        sender_id: str | None = None
    ) -> str:
        """
        Sends SMS via telecom gateway. Returns external provider_reference.
        Raises: ProviderTransientError, ProviderFatalError.
        """
        ...

    async def send_push(
        self,
        device_tokens: list[str],
        title: str,
        body: str,
        data: dict[str, str]
    ) -> str:
        """
        Dispatches mobile push notification via APNs / FCM.
        Returns external provider_reference.
        """
        ...
```

### 9.2 Transactional Email Architecture
1. **RFC 822 Metadata Embedding**: All outbound transactional emails embed custom tracking headers allowing incoming webhooks to correlate with database records:
   - `X-PsychHub-Notification-ID: <uuid>`
   - `X-PsychHub-Delivery-ID: <uuid>`
   - `X-PsychHub-Category: <security|clinical|financial|administrative|operational|marketing>`
2. **MIME Structure**: Emails are transmitted as `multipart/alternative` containing both:
   - `text/html`: Fully compiled, sanitized, responsive HTML body.
   - `text/plain`: Plaintext fallback for low-bandwidth clients or screen readers.
3. **Unsubscribe Headers**: Marketing and operational newsletter emails MUST include standard list-unsubscribe headers:
   - `List-Unsubscribe: <https://psychhub.ke/api/v1/users/unsubscribe?token=...>`
   - `List-Unsubscribe-Post: List-Unsubscribe=One-Click`

### 9.3 SMS Telephony Architecture (East Africa / Kenya Focus)
1. **Phone Number Normalization**: All recipient phone numbers must be parsed and validated into strict **E.164** format (e.g., `+2547XXXXXXXX` for Kenya) prior to transmission. Invalid numbers immediately transition to `FAILED` with `error_details = 'INVALID_E164_PHONE_NUMBER'`.
2. **Encoding & Concatenation**:
   - Standard GSM 7-bit alphabet: Maximum 160 characters per single SMS segment; 153 characters per segment for multi-part messages.
   - UCS-2 Unicode: If emojis or special characters are present, maximum 70 characters per segment; 67 characters per segment for multi-part.
   - Operational Rule: Outbound system SMS notifications MUST adhere to GSM 7-bit to prevent multi-segment billing inflation and delivery splitting.

### 9.4 Push Notification Architecture
1. **Payload Structure**: Comprises a notification object (`title`, `body`) and a custom data dictionary (`action_url`, `notification_id`).
2. **Token Invalidation**: If the push gateway responds with `NotRegistered` or `InvalidRegistrationToken`, the corresponding device token is immediately deactivated in the user profile to prevent wasted subsequent network hops.

---

## 10. Provider Webhook Ingestion & Telemetry Architecture

### 10.1 Webhook Verification & Security Pipeline
External delivery webhooks (e.g., SendGrid, Postmark, Twilio, Africa's Talking) are ingested through a unified security pipeline:

```
[Inbound Webhook HTTP POST]
             │
             ▼
[Step 1: Cryptographic Signature Verification]
  ├─ Verify HMAC-SHA256 signature using provider webhook secret
  └─ If signature invalid: Return HTTP 401 Unauthorized (Abort)
             │
             ▼
[Step 2: Replay Attack Defense]
  ├─ Extract Webhook Timestamp Header
  ├─ Verify |current_time - webhook_time| <= 300 seconds (5 minutes)
  └─ If expired: Return HTTP 400 Bad Request (Replay Attack Rejected)
             │
             ▼
[Step 3: Webhook Event Deduplication]
  ├─ Check Redis SETNX `psychhub:webhook:processed:{event_id}` (TTL: 24h)
  └─ If duplicate: Return HTTP 200 OK (Idempotent Acknowledgment)
             │
             ▼
[Step 4: Asynchronous Processing & DB Mutation]
  ├─ Map Provider Status -> Phase 5 DB Status ('delivered', 'failed', 'bounced')
  ├─ UPDATE notification_deliveries SET delivery_status = ..., delivered_at = ...
  └─ Return HTTP 200 OK
```

### 10.2 Event Type Ingestion Mapping

| Vendor Event Name | Internal Event | Target DB `delivery_status` | System Action & Side Effects |
|---|---|---|---|
| `delivered`, `delivered_message`, `DeliveryReport: Success` | `DELIVERY_SUCCESS` | `'delivered'` | Update `delivered_at = event.timestamp`. Record latency metrics. |
| `deferred`, `transient_error` | `DELIVERY_DEFERRED` | `'pending'` | Log delay warning. Worker continues scheduled backoff loop. |
| `bounce` (hard), `invalid_number` | `DELIVERY_HARD_BOUNCE` | `'bounced'` | Update `error_details = event.bounce_reason`. Add recipient address to Redis suppression set `psychhub:suppressed:addresses`. |
| `spamreport`, `complaint` | `DELIVERY_COMPLAINT` | `'failed'` | Set `error_details = 'Spam complaint recorded'`. Auto-disable marketing subscription in user preferences. Record `AuditEvent`. |
| `dropped`, `rejected` | `DELIVERY_DROPPED` | `'failed'` | Set `error_details = event.drop_reason`. |

---

## 11. Security, Clinical Privacy & Redaction Standards

### 11.1 Sensitive Clinical Data Exclusion Mandate
In strict compliance with healthcare ethics and the Kenya DPA 2019:
1. **Prohibition of Sensitive Payloads**: Under NO circumstances shall an external SMS, push notification, or email subject line contain:
   - Diagnostic labels (e.g., "Depression", "Bipolar Disorder", "Schizophrenia").
   - Detailed clinical session intake notes or therapist case evaluations.
   - Safeguarding incident descriptions (e.g., suicidal ideation, abuse disclosures).
   - Prescription or medication names.
2. **Neutral Message Pattern**: Notifications must use non-stigmatizing, neutral notification language:
   - *Prohibited*: `"Your intake assessment for Major Depressive Disorder has been reviewed by Dr. Ochieng."`
   - *Compliant*: `"You have a new clinical update from Dr. Ochieng. Please log in to your secure PsychHub portal to view."`
3. **Action URLs**: All details must reside behind the authenticated portal accessible via `action_url` (e.g., `https://psychhub.ke/portal/sessions/018f2d5e`).

### 11.2 PII Redaction in Operational Logs
Logs emitted by the communication engine must redact all PII and security credentials before writing to disk or streaming to Group A log aggregators:
- Email addresses: Redacted to `j***@domain.com`.
- Phone numbers: Redacted to `+254***5678`.
- OTP codes and reset tokens: Completely replaced with `[REDACTED]`.

---

## 12. Operational Monitoring, Metrics & Observability

### 12.1 Prometheus Metrics Catalog
The communication engine exports standard Prometheus metrics scraped by Group A infrastructure:

| Metric Identifier | Metric Type | Labels | Description |
|---|---|---|---|
| `notification_requests_total` | Counter | `category`, `priority` | Total notifications requested by domain services. |
| `notification_deliveries_total` | Counter | `channel`, `status` | Total delivery attempts partitioned by channel and outcome (`delivered`, `failed`, `bounced`). |
| `notification_delivery_duration_seconds` | Histogram | `channel` | End-to-end latency from creation to gateway confirmation. |
| `notification_retries_total` | Counter | `channel`, `attempt` | Total retry attempts scheduled. |
| `notification_dlq_total` | Counter | `channel`, `reason` | Total terminal messages routed to Dead-Letter Queue. |
| `notification_suppressed_total` | Counter | `category`, `reason` | Total notifications suppressed due to user opt-outs or quiet hours. |
| `notification_unread_inbox_gauge` | Gauge | `user_id` | Sampled unread in-app notification count. |

### 12.2 Health Checks & Readiness Probes
1. **Liveness Probe** (`/health/live`): Confirms FastAPI process responsive.
2. **Readiness Probe** (`/health/ready`): Confirms:
   - PostgreSQL connection pool healthy (able to execute `SELECT 1`).
   - Redis queue broker connection responsive (`PING -> PONG`).
   - Template engine cache initialized.

---

## 13. Testing Scenarios & Verification Matrix

### 13.1 Verification Scenarios
| Scenario ID | Test Name | Target Invariant | Execution Command / Method | Expected Result |
|---|---|---|---|---|
| `TC-COMM-01` | Database Check Constraints | `ck_delivery_channel` and `ck_delivery_status` reject illegal values | Execute SQL insert with invalid channel `'whatsapp'` and invalid status `'queued'` | Database engine raises `CheckViolation` constraint error; transaction rolls back. |
| `TC-COMM-02` | Template Version Snapshotting | Updating template body creates a new row in `notification_template_versions` | Invoke template update API with new body text | Version count increments; original version row preserved; live template record updated. |
| `TC-COMM-03` | Jittered Backoff Mathematical Monotonicity | Delay increases exponentially with random jitter ceiling | Unit test executing delay calculation across 1,000 randomized iterations | Delay for attempt $a$ strictly bounded by $[30 \times 2^a, 30 \times 2^a + 5.0]$; never exceeds 1800s. |
| `TC-COMM-04` | Mandatory Non-Opt-Out Security Alerts | Security notifications dispatch even if user opted out of email | User sets `email_enabled = False`; system triggers `auth_password_reset` | Preference check bypassed; `NotificationDelivery` created for `email`; message enqueued. |
| `TC-COMM-05` | DLQ Terminal Routing | Failed delivery routing to DLQ upon exceeding max retries | Mock communication transport returning permanent 500 error; run worker through max retries | Record marked `'failed'` in DB; message payload appended to `psychhub:queue:notifications:dlq`. |
| `TC-COMM-06` | Webhook Signature Verification & Idempotency | Tampered webhook rejected; duplicate webhook acknowledged idempotently | Send webhook with invalid HMAC signature; replay identical payload twice | First invalid request rejected with 401; valid duplicate returns 200 with zero duplicate DB mutations. |

---

## 14. Acceptance Criteria & Readiness Sign-Off

### 14.1 Acceptance Checklist
- [x] Full engineering specification for BE-WS13 Operational Shared Services completed with zero placeholder sections (`TODO`, `TBD`).
- [x] Clear architectural boundaries established separating Group A foundation infrastructure from Group F domain communication capabilities.
- [x] Comprehensive delivery lifecycle state machine defined and mapped to Phase 5 PostgreSQL check constraints (`ck_delivery_status`).
- [x] Truncated exponential backoff with full jitter mathematically formulated ($\text{Delay} = \min(1800, 30 \times 2^{\text{attempt}} + \text{jitter})$) with Redis DLQ isolation.
- [x] User notification preferences, channel toggles, and mandatory non-opt-outable security/financial rules strictly enforced under Kenya DPA 2019.
- [x] Provider-agnostic adapter interfaces and signed webhook ingestion pipelines specified without hardcoding unapproved vendor SDKs.
- [x] Verified against Phase 5 database models (`notification_templates`, `notification_template_versions`, `notifications`, `notification_deliveries`).

**Specification Sign-Off**:
- **Author**: Agent F_WORKER_M2 (Specialist Engineering Drafter)
- **Approved for Phase 6 Wave 1**: 2026-11-10
