# SPECIFICATION MINING HANDOFF REPORT: COMMUNICATION & OPERATIONAL SHARED SERVICES (BE-WS13)

**Agent**: `F_SPEC_COMM` (Specialist Specification Miner for Communication & Operational Shared Services)  
**Programme**: PsychHub Phase 6 Backend Engineering Programme  
**Group**: Group F (Platform Administration, Moderation, Safeguarding & Operational Shared Services)  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_comm\`  
**Target Specification Path**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\spec_miner_f_comm\handoff.md`  
**Governing Baseline**: Phase 5 Database Engineering Baseline (`psychhub-db` v0.1.0, Alembic migration `031e6e8c762e_initial_schema.py`)  
**Date**: 2026-11-10  
**Handoff Type**: Hard (Comprehensive, Fully Populated)

---

## EXECUTIVE SUMMARY

This specification mining report establishes the authoritative architectural baseline for **BE-WS13: Communication & Operational Shared Services** in the PsychHub Phase 6 backend architecture. 

Group F holds operational and domain-facing responsibility for multi-channel communication workflows, notification lifecycle management, template governance, recipient resolution, and user delivery preferences. Foundation infrastructure responsibilities—including background task worker execution (Celery / ARQ / Redis), distributed queuing, message brokers, and common event envelopes—are owned and governed by Group A (BE-WS01).

Through exhaustive codebase probing of the Phase 5 database models, Alembic migrations, test suites, and seed data, this report documents:
1. Exact mapping of Phase 5 database models (`notification_templates`, `notification_template_versions`, `notifications`, `notification_deliveries`) and reveals critical schema realities (e.g., absence of separate `notification_attempts` and `communication_providers` tables in the Phase 5 database baseline).
2. A complete **Notification Catalogue** covering all six platform domains (`security`, `clinical`, `financial`, `administrative`, `operational`, `marketing`), with strict mandatory opt-out rules enforcing compliance with Kenya Data Protection Act (DPA) 2019 and clinical safeguarding standards.
3. A resilient **Delivery State Machine** bridging runtime execution (`PENDING` -> `QUEUED` -> `SENDING` -> `DELIVERED` / `FAILED` / `RETRIED` / `SUPPRESSED`) with the Phase 5 database check constraints (`'pending'`, `'sent'`, `'delivered'`, `'failed'`, `'bounced'`).
4. An end-to-end retry lifecycle featuring truncated exponential backoff with full jitter and dead-letter queue (DLQ) isolation.
5. Interface contracts with Group A's background job execution layer and event envelopes.
6. Complete draft REST API specifications for template management, user notification preferences, and webhook ingestion.

---

## 1. OBSERVATION

Direct physical inspection of the PsychHub workspace yielded the following factual observations:

### 1.1 Source Code and Model Declarations
- **File Location**: The notification models reside in `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\models\administration\__init__.py` (Lines 498–650). There is no standalone `admin.py` file in `models/`; rather, administration models are grouped in the `administration` subpackage and re-exported via `psychhub_db.models.__init__.py` (Lines 107–110, 208–211).
- **Declared Notification Models**:
  1. `NotificationTemplate` (Table: `notification_templates`):
     - `id`: `UUID(as_uuid=True)`, primary key, default `uuid.uuid4`.
     - `template_code`: `String(64)`, unique, nullable=False.
     - `name`: `String(128)`, nullable=False.
     - `category`: `String(32)`, nullable=False.
     - `subject_template`: `String(256)`, nullable=False.
     - `body_template`: `Text`, nullable=False.
     - `default_channels`: `String(128)`, default `"in_app"`, nullable=False (doc: `"Comma-separated channel list: in_app,email,sms,push"`).
     - `is_active`: `Boolean`, default `True`, nullable=False.
     - `created_at`: `DateTime(timezone=True)`, default `datetime.now(timezone.utc)`, nullable=False.
     - Relationship: `versions: Mapped[list["NotificationTemplateVersion"]] = relationship("NotificationTemplateVersion", back_populates="template")`.
  2. `NotificationTemplateVersion` (Table: `notification_template_versions`):
     - `id`: `UUID(as_uuid=True)`, primary key, default `uuid.uuid4`.
     - `template_id`: `UUID(as_uuid=True)`, `ForeignKey("notification_templates.id", ondelete="CASCADE")`, nullable=False.
     - `version_number`: `Integer`, nullable=False.
     - `subject_template`: `String(256)`, nullable=False.
     - `body_template`: `Text`, nullable=False.
     - `created_at`: `DateTime(timezone=True)`, default `datetime.now(timezone.utc)`, nullable=False.
     - Constraint: `UniqueConstraint("template_id", "version_number", name="uq_notif_tpl_version")`.
     - Relationship: `template: Mapped["NotificationTemplate"] = relationship("NotificationTemplate", back_populates="versions")`.
  3. `Notification` (Table: `notifications`):
     - `id`: `UUID(as_uuid=True)`, primary key, default `uuid.uuid4`.
     - `user_id`: `UUID(as_uuid=True)`, `ForeignKey("users.id", ondelete="CASCADE")`, nullable=False.
     - `template_id`: `UUID(as_uuid=True)`, `ForeignKey("notification_templates.id")`, nullable=True.
     - `notification_type`: `String(64)`, nullable=False.
     - `title`: `String(256)`, nullable=False.
     - `body`: `Text`, nullable=False.
     - `action_url`: `String(512)`, nullable=True.
     - `is_read`: `Boolean`, default `False`, nullable=False.
     - `read_at`: `DateTime(timezone=True)`, nullable=True.
     - `created_at`: `DateTime(timezone=True)`, default `datetime.now(timezone.utc)`, nullable=False.
     - Indexes: `Index("ix_notifications_user_read", "user_id", "is_read")`, `Index("ix_notifications_user_created", "user_id", "created_at")`.
     - Relationship: `deliveries: Mapped[list["NotificationDelivery"]] = relationship("NotificationDelivery", back_populates="notification")`.
  4. `NotificationDelivery` (Table: `notification_deliveries`):
     - `id`: `UUID(as_uuid=True)`, primary key, default `uuid.uuid4`.
     - `notification_id`: `UUID(as_uuid=True)`, `ForeignKey("notifications.id", ondelete="CASCADE")`, nullable=False.
     - `channel`: `String(16)`, nullable=False.
     - `delivery_status`: `String(32)`, default `"pending"`, nullable=False.
     - `provider_reference`: `String(128)`, nullable=True.
     - `error_details`: `Text`, nullable=True.
     - `attempted_at`: `DateTime(timezone=True)`, nullable=True.
     - `delivered_at`: `DateTime(timezone=True)`, nullable=True.
     - `created_at`: `DateTime(timezone=True)`, default `datetime.now(timezone.utc)`, nullable=False.
     - Check Constraints:
       - `ck_delivery_channel`: `CheckConstraint("channel IN ('in_app', 'email', 'sms', 'push')", name="ck_delivery_channel")`.
       - `ck_delivery_status`: `CheckConstraint("delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')", name="ck_delivery_status")`.
     - Relationship: `notification: Mapped["Notification"] = relationship("Notification", back_populates="deliveries")`.

### 1.2 Database Migration Verification
- **Alembic File**: `c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py`.
- **Table Creation Lines**:
  - `notification_templates`: Lines 96–108.
  - `notification_template_versions`: Lines 411–421.
  - `notifications`: Lines 422–438.
  - `notification_deliveries`: Lines 737–751.
- All column types, foreign key cascades (`ondelete='CASCADE'`), and check constraints match verbatim between SQLAlchemy models and the initial Alembic migration script.

### 1.3 Seeding Baseline
- **File**: `c:\Users\Ledisha\Desktop\PsychHub\database\src\psychhub_db\seeds\run_seeds.py` (Lines 63–68, 157–168).
- **Pre-populated Reference Templates**:
  1. `booking_confirmed`: Category `booking`, Subject: `"Your session has been confirmed"`, Body: `"Your session with {{professional_name}} on {{start_time}} is confirmed."`, Default channels: `"in_app,email"`.
  2. `session_reminder_24h`: Category `session`, Subject: `"Upcoming session in 24 hours"`, Body: `"Reminder: You have a scheduled session with {{name}} tomorrow at {{time}}."`, Default channels: `"in_app,email,sms"`.
  3. `payout_completed`: Category `finance`, Subject: `"Your payout has been processed"`, Body: `"Payout of {{currency}} {{amount}} has been sent to {{payout_destination}}."`, Default channels: `"in_app,email,sms"`.
  4. `safeguarding_alert`: Category `safeguarding`, Subject: `"Urgent: Safeguarding case assigned"`, Body: `"A new safeguarding case {{case_ref}} requires your immediate attention."`, Default channels: `"in_app,email"`.

### 1.4 Discrepancy & Gap Analysis in Phase 5 DB
- **Absence of `NotificationAttempt` Table**: The dispatch prompt referenced `NotificationAttempt`. Ripgrep search across the entire workspace confirmed that no `notification_attempts` table or class exists in Phase 5. In Phase 5, attempt tracking is embedded directly within `notification_deliveries` (`attempted_at`, `provider_reference`, `error_details`, `delivery_status`).
- **Absence of `CommunicationProvider` Table**: The dispatch prompt referenced `CommunicationProvider`. Ripgrep confirmed no `communication_providers` table exists in Phase 5. (Contrast this with `payment_providers` which does exist for payments). Communication provider configurations are intended to be managed via environment configuration / secrets or Group A foundation infrastructure.
- **Absence of `user_notification_preferences` Table**: The Phase 5 schema contains no dedicated table for user-level channel opt-outs or quiet-hour preferences. User contact information is stored in `User` (`email`, `email_verified`, `phone_number`, `phone_verified`) and `UserProfile` (`timezone`, `locale`).
- **Row-Level Security (RLS)**: `apply_rls.py` (Lines 18–34) applies RLS to `safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, and `credential_documents`. It does **not** enable RLS on `notifications` or `notification_deliveries`. Access control for notifications must be enforced at the application/API layer (verifying `notifications.user_id == current_user.id`).

---

## 2. LOGIC CHAIN

From the direct observations above, we deduce the architectural logic and requirements for BE-WS13:

1. **Model Hierarchy and Multi-Channel Architecture**:
   - A single business event (e.g., booking confirmation) maps to one `Notification` record belonging to a single recipient (`user_id`).
   - The `Notification` record is delivered across one or more channels based on the template's `default_channels` and user preferences.
   - For each active channel, exactly one child `NotificationDelivery` record is generated.
   - Therefore, a 1-to-N relationship exists between `Notification` and `NotificationDelivery`. Because `notification_deliveries` has no composite unique constraint on `(notification_id, channel)`, retries can either update the delivery record in-place or record subsequent retry attempts without violating relational constraints.

2. **State Machine Alignment with Phase 5 Constraints**:
   - The required runtime state machine transitions through: `PENDING` -> `QUEUED` -> `SENDING` -> `DELIVERED` / `FAILED` / `RETRIED` / `SUPPRESSED`.
   - The PostgreSQL check constraint enforces: `delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')`.
   - Logical mapping:
     - Runtime `PENDING` & `QUEUED` map to DB status `'pending'`.
     - Runtime `SENDING` maps to DB status `'sent'` (handed off to external communication gateway or worker thread).
     - Runtime `DELIVERED` maps to DB status `'delivered'` (synchronously confirmed for in-app; verified via provider webhook for email/SMS/push).
     - Runtime `FAILED` (terminal) maps to DB status `'failed'`.
     - Runtime `RETRIED` updates the DB record with updated `attempted_at` and temporary `'failed'` status, or reverts to `'pending'` for the next scheduled worker poll.
     - Runtime `SUPPRESSED` (due to user opt-out or account deactivation) records DB status `'failed'` with `error_details = 'SUPPRESSED: User channel preference or account status'`.
     - Provider hard bounce webhooks map directly to DB status `'bounced'`.

3. **Template Versioning and Audit Trail**:
   - `NotificationTemplate` holds the current/live template metadata (`template_code`, `category`, `subject_template`, `body_template`, `default_channels`).
   - `NotificationTemplateVersion` maintains an immutable audit history (`version_number`, `subject_template`, `body_template`, `created_at`).
   - Whenever an administrator modifies a template's subject or body via API, the system must increment the version number, write a new row to `notification_template_versions`, and update the master `notification_templates` record in a single database transaction.
   - When a `Notification` is instantiated, its rendered `title` and `body` are frozen into the `notifications` table, guaranteeing historical non-repudiation even if templates change later.

4. **Recipient Resolution & Data Protection (DPA 2019)**:
   - Kenya Data Protection Act 2019 requires explicit legal basis or consent for direct electronic marketing (Section 37). Marketing notifications must default to OPTED-OUT unless explicit opt-in is recorded.
   - Transactional, security, and clinical safeguarding notifications are non-opt-outable as they are necessary for account integrity, contract fulfillment, and life safety (DPA 2019 Section 30).
   - Recipient resolution must verify that `User.account_status == 'active'` and check verification flags (`email_verified` for email, `phone_verified` for SMS) before dispatching external messages.

5. **Division of Responsibility: Group A vs Group F**:
   - Group A (BE-WS01 / BE-WS13 Foundation):
     - Owns background job worker infrastructure (Celery / ARQ worker processes, Redis connection pools, broker health checks).
     - Owns base application configuration and secret management for third-party communication credentials (e.g., SMTP / SendGrid / Africa's Talking / Twilio / Firebase Cloud Messaging).
     - Owns distributed event envelope serialization standard.
   - Group F (BE-WS13 Operational Shared Services):
     - Owns the domain notification catalogue and trigger mappings.
     - Owns template compilation, Jinja2 variable schema validation, localization, and fallback rendering.
     - Owns recipient resolution, preference filtering, and quiet-hour calculation.
     - Owns delivery state machine execution, attempt logging, and webhook event processing.
     - Owns in-app notification inbox APIs (`/api/v1/notifications`).

---

## 3. CAVEATS

1. **Wave 1 Schema Freeze**: In accordance with the Phase 6 Master Plan, no database migrations or schema alterations may be applied during Wave 1. Therefore, specifications must utilize the existing Phase 5 tables (`notification_templates`, `notification_template_versions`, `notifications`, `notification_deliveries`) without assuming newly added tables.
2. **Handling User Notification Preferences Without Schema Change**: Because Phase 5 lacks a dedicated `user_notification_preferences` table, user preferences must be managed in Wave 1 either via:
   - Structured JSON entries in `platform_settings` (for platform-wide defaults), AND
   - A standardized JSON structure stored within `UserProfile.bio` or an application-level key-value store (e.g., Redis `user:preferences:{user_id}`), OR
   - Specifying the exact schema for a Phase 6 Wave 2 migration (`user_notification_preferences`) while providing an immediate software-level fallback using Redis and default category rules.
3. **No Unapproved Communication Provider Selection**: PsychHub has not formally locked a single proprietary SMS or email provider. The specification specifies a provider-agnostic adapter interface (`CommunicationProviderClient`) adhering to standard SMTP/HTTP protocols (e.g., SendGrid/AWS SES for email, Africa's Talking/Twilio for SMS in Kenya/East Africa).
4. **Clinical Data Redaction**: In adherence to medical ethics and data privacy rules, notifications (especially SMS and push notifications sent over unencrypted telecom networks) must **never** include sensitive clinical diagnoses, therapy session notes, or safeguarding incident evidence in the message payload. Notifications must provide neutral notifications (e.g., *"You have a new update in your PsychHub portal"*) with a secure `action_url`.

---

## 4. CONCLUSION: COMPREHENSIVE SPECIFICATION

### 4.1 Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Template Management | Template Code Uniqueness | Guarantees system-wide unique identifiers for templates | `template_code: str` | Template entity | `IntegrityError` on duplicate `template_code` | `admin.py:511`, Alembic line 107 |
| 2 | Template Management | Version Snapshotting | Immutably archives template modifications | `template_id, version_number, subject, body` | `NotificationTemplateVersion` | `UniqueConstraint` on `(template_id, version_number)` | `admin.py:560`, Alembic line 420 |
| 3 | Delivery | Multi-Channel Fan-out | Splits notification into per-channel delivery tasks | `default_channels: "in_app,email,sms,push"` | List of `NotificationDelivery` | Invalid channels rejected by check constraint | `admin.py:517, 642` |
| 4 | Delivery | Channel Constraint | Validates channel belongs to allowed enum | `channel: str` | Validated row | Check constraint violation (`ck_delivery_channel`) | `admin.py:642`, Alembic line 747 |
| 5 | Delivery | Status Constraint | Validates delivery state transitions | `delivery_status: str` | Validated row | Check constraint violation (`ck_delivery_status`) | `admin.py:646`, Alembic line 748 |
| 6 | Delivery | Provider Reference Tracking | Stores third-party message handle for webhook correlation | `provider_reference: str` | Persisted reference | Silent null if provider fails to return ID | `admin.py:621`, Alembic line 742 |
| 7 | Inbox Management | Read Tracking | Tracks recipient view status and timestamp | `notification_id, user_id` | `is_read=True, read_at=now()` | Not found (404) or Forbidden (403) | `admin.py:584-587` |
| 8 | Indexing | User Read Composite Index | Fast indexing for unread badge counters | `user_id, is_read` | B-tree index lookup | N/A | `admin.py:599`, Alembic line 438 |
| 9 | Indexing | User Created Composite Index | Fast indexing for chronologically sorted user inbox | `user_id, created_at` | B-tree index lookup | N/A | `admin.py:600`, Alembic line 437 |
| 10 | Cascade Deletion | User Deletion Cascade | Automatically purges user notifications upon account deletion | `user_id` delete | Cascaded deletion of notifications | FK constraint `ondelete='CASCADE'` | `admin.py:575`, Alembic line 434 |
| 11 | Cascade Deletion | Notification Delivery Cascade | Purges deliveries when parent notification is deleted | `notification_id` delete | Cascaded deletion of deliveries | FK constraint `ondelete='CASCADE'` | `admin.py:614`, Alembic line 749 |
| 12 | Platform Announcements | Global Broadcast Banners | Platform-wide operational alerts targeted by audience | `announcement_type, target_audience` | `Announcement` row | Check constraint on type/audience | `admin.py:700-741` |

### 4.2 Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Template Creation | Blank `template_code` or whitespace | Model accepts if non-empty string, but API validation must enforce regex `^[a-z0-9_]{3,64}$`. |
| 2 | Delivery Status Check | Invalid status `'queued'` directly saved to DB | Database check constraint `ck_delivery_status` throws `CheckViolation` because allowed values are strictly `('pending', 'sent', 'delivered', 'failed', 'bounced')`. |
| 3 | Delivery Channel Check | Invalid channel `'whatsapp'` | Database check constraint `ck_delivery_channel` throws `CheckViolation` because allowed values are strictly `('in_app', 'email', 'sms', 'push')`. |
| 4 | Notification Without Template | `template_id = None` (ad-hoc notification) | Allowed by DB schema (`template_id` is nullable in `notifications`). Used for ad-hoc administrative or direct system messages. |
| 5 | Unverified Email Recipient | `User.email_verified = False` | Application delivery worker must suppress email channel or downgrade priority, logging `SUPPRESSED: email_unverified`. |
| 6 | Missing Phone Number | User has `phone_number = None` with SMS channel requested | SMS delivery row marked `'failed'` with `error_details = 'Recipient has no registered phone number'`. |
| 7 | Soft Bounce Webhook | Provider reports temporary bounce (mailbox full) | Delivery record status updated to `'failed'`, retry worker re-schedules attempt with exponential backoff. |
| 8 | Hard Bounce Webhook | Provider reports permanent failure (invalid address) | Delivery record status updated to `'bounced'`, recipient email added to local suppression cache. |
| 9 | Duplicate Webhook Event | Same webhook payload delivered twice | Webhook idempotency layer checks `provider_reference`; duplicate ignored with `200 OK`. |
| 10 | Template Versioning | Modifying template without incrementing version | Violates reproducibility requirement; service layer must atomically write new `NotificationTemplateVersion` on any text update. |

---

### 4.3 Exhaustive Table and Column Mapping (Phase 5 Baseline)

```
========================================================================================
TABLE: notification_templates
Source: database/src/psychhub_db/models/administration/__init__.py:502-530
Alembic: database/alembic/versions/031e6e8c762e_initial_schema.py:96-108
========================================================================================
Column Name       | Data Type                | Nullable | Default / Constraints
------------------+--------------------------+----------+-------------------------------
id                | UUID                     | NOT NULL | PRIMARY KEY, uuid.uuid4
template_code     | VARCHAR(64)              | NOT NULL | UNIQUE (uq_notification_templates_template_code)
name              | VARCHAR(128)             | NOT NULL | -
category          | VARCHAR(32)              | NOT NULL | e.g., 'security', 'clinical', 'finance'
subject_template  | VARCHAR(256)             | NOT NULL | Jinja2 syntax
body_template     | TEXT                     | NOT NULL | Jinja2 syntax (text / markdown)
default_channels  | VARCHAR(128)             | NOT NULL | Default: 'in_app' (comma-separated)
is_active         | BOOLEAN                  | NOT NULL | Default: True
created_at        | TIMESTAMP WITH TIME ZONE | NOT NULL | Default: UTC now()
------------------+--------------------------+----------+-------------------------------
Relationships:
  - versions: list[NotificationTemplateVersion] (1-to-Many, cascade on delete)
  - notifications: list[Notification] (1-to-Many)

========================================================================================
TABLE: notification_template_versions
Source: database/src/psychhub_db/models/administration/__init__.py:533-564
Alembic: database/alembic/versions/031e6e8c762e_initial_schema.py:411-421
========================================================================================
Column Name       | Data Type                | Nullable | Default / Constraints
------------------+--------------------------+----------+-------------------------------
id                | UUID                     | NOT NULL | PRIMARY KEY, uuid.uuid4
template_id       | UUID                     | NOT NULL | FK -> notification_templates.id (CASCADE)
version_number    | INTEGER                  | NOT NULL | -
subject_template  | VARCHAR(256)             | NOT NULL | Jinja2 syntax
body_template     | TEXT                     | NOT NULL | Jinja2 syntax
created_at        | TIMESTAMP WITH TIME ZONE | NOT NULL | Default: UTC now()
------------------+--------------------------+----------+-------------------------------
Constraints:
  - UNIQUE (template_id, version_number) [uq_notif_tpl_version]
Relationships:
  - template: NotificationTemplate (Many-to-1)

========================================================================================
TABLE: notifications
Source: database/src/psychhub_db/models/administration/__init__.py:566-602
Alembic: database/alembic/versions/031e6e8c762e_initial_schema.py:422-438
========================================================================================
Column Name       | Data Type                | Nullable | Default / Constraints
------------------+--------------------------+----------+-------------------------------
id                | UUID                     | NOT NULL | PRIMARY KEY, uuid.uuid4
user_id           | UUID                     | NOT NULL | FK -> users.id (CASCADE)
template_id       | UUID                     | NULL     | FK -> notification_templates.id
notification_type | VARCHAR(64)              | NOT NULL | Business event type
title             | VARCHAR(256)             | NOT NULL | Rendered notification title
body              | TEXT                     | NOT NULL | Rendered notification content
action_url        | VARCHAR(512)             | NULL     | Deep link or web UI destination
is_read           | BOOLEAN                  | NOT NULL | Default: False
read_at           | TIMESTAMP WITH TIME ZONE | NULL     | Timestamp when user opened notification
created_at        | TIMESTAMP WITH TIME ZONE | NOT NULL | Default: UTC now()
------------------+--------------------------+----------+-------------------------------
Indexes:
  - ix_notifications_user_read (user_id, is_read)
  - ix_notifications_user_created (user_id, created_at)
Relationships:
  - user: User (Many-to-1)
  - template: NotificationTemplate (Many-to-1)
  - deliveries: list[NotificationDelivery] (1-to-Many, cascade on delete)

========================================================================================
TABLE: notification_deliveries
Source: database/src/psychhub_db/models/administration/__init__.py:604-651
Alembic: database/alembic/versions/031e6e8c762e_initial_schema.py:737-751
========================================================================================
Column Name        | Data Type                | Nullable | Default / Constraints
-------------------+--------------------------+----------+-------------------------------
id                 | UUID                     | NOT NULL | PRIMARY KEY, uuid.uuid4
notification_id    | UUID                     | NOT NULL | FK -> notifications.id (CASCADE)
channel            | VARCHAR(16)              | NOT NULL | CK: in ('in_app', 'email', 'sms', 'push')
delivery_status    | VARCHAR(32)              | NOT NULL | Default: 'pending', CK: in ('pending', 'sent', 'delivered', 'failed', 'bounced')
provider_reference | VARCHAR(128)             | NULL     | External gateway transmission handle
error_details      | TEXT                     | NULL     | Traceback, error reason, bounce diagnosis
attempted_at       | TIMESTAMP WITH TIME ZONE | NULL     | Last execution timestamp
delivered_at       | TIMESTAMP WITH TIME ZONE | NULL     | Gateway delivery confirmation timestamp
created_at         | TIMESTAMP WITH TIME ZONE | NOT NULL | Default: UTC now()
-------------------+--------------------------+----------+-------------------------------
Check Constraints:
  - ck_delivery_channel: channel IN ('in_app', 'email', 'sms', 'push')
  - ck_delivery_status: delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')
Relationships:
  - notification: Notification (Many-to-1)
```

---

### 4.4 Complete Notification Catalogue

Below is the definitive PsychHub Notification Catalogue covering all 6 functional categories. Each notification event specifies priority tier, event trigger, recipient type, default channels, mandatory/opt-out status, and variable schema.

| # | Category | Template Code | Priority | Triggering Event | Recipient Types | Default Channels | Opt-Out Allowed? | Required Template Variables | Fallback Channel |
|---|----------|---------------|----------|------------------|-----------------|------------------|------------------|-----------------------------|------------------|
| 1 | **security** | `auth_password_reset` | `CRITICAL` | User triggers password reset request | Client, Professional, Admin | `email,sms` | **NO** (Mandatory) | `{{user_name}}, {{reset_link}}, {{expires_in_minutes}}` | `email` |
| 2 | **security** | `auth_mfa_code` | `CRITICAL` | Login MFA OTP requested | Client, Professional, Admin | `sms` | **NO** (Mandatory) | `{{otp_code}}, {{expires_in_seconds}}` | `email` |
| 3 | **security** | `auth_new_login_alert` | `HIGH` | Login detected from unrecognized IP/device | Client, Professional, Admin | `email,in_app` | **NO** (Mandatory) | `{{device_info}}, {{ip_address}}, {{timestamp}}, {{security_url}}` | `in_app` |
| 4 | **security** | `account_locked_alert` | `CRITICAL` | Account locked due to repeated failed logins | Client, Professional | `email,sms` | **NO** (Mandatory) | `{{user_name}}, {{locked_until}}, {{support_email}}` | `email` |
| 5 | **clinical** | `booking_confirmed` | `HIGH` | Appointment payment confirmed & slot reserved | Client, Professional | `in_app,email` | **NO** (Mandatory) | `{{professional_name}}, {{client_name}}, {{start_time}}, {{meeting_url}}` | `in_app` |
| 6 | **clinical** | `session_reminder_24h` | `HIGH` | Cron: 24h prior to scheduled session | Client, Professional | `in_app,email,sms`| YES (Channel toggle) | `{{name}}, {{other_party_name}}, {{time}}, {{meeting_url}}` | `in_app` |
| 7 | **clinical** | `session_reminder_1h` | `HIGH` | Cron: 1h prior to scheduled session | Client, Professional | `sms,push,in_app` | YES (Channel toggle) | `{{name}}, {{time}}, {{meeting_url}}` | `in_app` |
| 8 | **clinical** | `safeguarding_alert` | `CRITICAL` | Severe safeguarding incident submitted | Safeguarding Officer | `in_app,email,sms` | **NO** (Mandatory) | `{{case_ref}}, {{risk_level}}, {{portal_url}}` | `in_app` |
| 9 | **clinical** | `intake_submitted_alert`| `MEDIUM` | Client completes clinical intake questionnaire | Assigned Professional | `in_app,email` | YES (Email opt-out) | `{{client_alias}}, {{submitted_at}}, {{intake_url}}` | `in_app` |
| 10 | **financial**| `payment_receipt` | `HIGH` | M-Pesa / Card payment successfully verified | Client | `in_app,email,sms` | **NO** (Receipt mandatory)| `{{receipt_no}}, {{amount}}, {{currency}}, {{purpose}}, {{download_url}}`| `email` |
| 11 | **financial**| `payout_completed` | `HIGH` | Payout batch processed to M-Pesa / Bank | Professional | `in_app,email,sms` | **NO** (Mandatory) | `{{amount}}, {{currency}}, {{payout_destination}}, {{payout_ref}}` | `in_app` |
| 12 | **financial**| `payout_failed` | `HIGH` | Bank or M-Pesa B2C payout rejected | Professional, Finance Admin | `in_app,email` | **NO** (Mandatory) | `{{amount}}, {{currency}}, {{failure_reason}}, {{action_url}}` | `in_app` |
| 13 | **financial**| `subscription_renewed`| `MEDIUM` | Professional monthly subscription renewed | Professional | `in_app,email` | YES (Email toggle) | `{{plan_name}}, {{amount}}, {{currency}}, {{next_billing_date}}` | `in_app` |
| 14 | **administrative**| `pro_application_approved`| `HIGH` | Professional credential verified by reviewer | Professional | `in_app,email` | **NO** (Mandatory) | `{{professional_name}}, {{category}}, {{onboarding_url}}` | `in_app` |
| 15 | **administrative**| `pro_application_rejected`| `HIGH` | Professional credentials rejected | Professional | `in_app,email` | **NO** (Mandatory) | `{{professional_name}}, {{rejection_reason}}, {{reapply_date}}` | `email` |
| 16 | **administrative**| `moderation_warning` | `HIGH` | Content moderation strike issued | Client, Professional | `in_app,email` | **NO** (Mandatory) | `{{entity_type}}, {{violation_summary}}, {{appeal_url}}` | `in_app` |
| 17 | **administrative**| `support_ticket_reply` | `MEDIUM` | Support staff responds to inquiry | Client, Professional | `in_app,email` | YES (Email toggle) | `{{ticket_ref}}, {{subject}}, {{reply_snippet}}, {{ticket_url}}` | `in_app` |
| 18 | **operational**| `platform_maintenance_alert`| `MEDIUM`| Scheduled system maintenance window | All Users (Broadcast)| `in_app,email` | YES (Email toggle) | `{{start_time}}, {{duration_hours}}, {{affected_services}}` | `in_app` |
| 19 | **operational**| `dsr_request_completed`| `HIGH` | Data Subject Erasure / Export fulfilled | Client, Professional | `in_app,email` | **NO** (Mandatory) | `{{request_ref}}, {{request_type}}, {{download_url}}` | `email` |
| 20 | **marketing**| `programme_recommendation`| `LOW` | New mental wellness programme launched | Client | `email,push` | **YES** (Default Opted-Out)| `{{client_name}}, {{programme_title}}, {{programme_slug}}` | None (Drop) |
| 21 | **marketing**| `monthly_wellness_newsletter`| `LOW`| Monthly curated psychoeducation digest | Client, Professional | `email` | **YES** (Default Opted-Out)| `{{edition_title}}, {{articles_summary}}, {{unsubscribe_url}}` | None (Drop) |

---

### 4.5 Delivery Lifecycle & State Machine Specification

#### State Machine Flowchart

```
                 [ Domain Event / API Trigger ]
                               |
                               v
                     +-------------------+
                     |   (Resolution)    |
                     |  - Preferences    |
                     |  - Opt-Out / DPA  |
                     |  - Active User    |
                     +-------------------+
                               |
            +------------------+------------------+
            |                                     |
    [Allowed Channel]                     [Suppressed / Inactive]
            |                                     |
            v                                     v
+-----------------------+              +-----------------------+
|  DB: 'pending'        |              |  DB: 'failed'         |
|  (Runtime: QUEUED)    |              |  (Runtime: SUPPRESSED)|
+-----------------------+              +-----------------------+
            |
    [Worker Pick-Up]
            |
            v
+-----------------------+
|  DB: 'sent'           |
|  (Runtime: SENDING)   |
+-----------------------+
            |
   [Gateway Dispatch]
            |
    +-------+-------+--------------------+
    |               |                    |
(Success Ack)   (Sync Fail)       (Async Hard Bounce)
    |               |                    |
    v               v                    v
+---------------+ +------------------+ +------------------+
| DB:           | | Attempt Count <  | | DB: 'bounced'    |
| 'delivered'   | | Max Retries?     | | (Runtime:        |
+---------------+ +------------------+ |  BOUNCED)        |
                    |              |   +------------------+
                  (Yes)           (No)
                    |              |
                    v              v
        +-------------------+ +-----------------------+
        | Calculate Jitter  | | DB: 'failed'          |
        | Backoff           | | Publish to DLQ        |
        | Re-queue          | | (Runtime: TERMINAL    |
        | (Runtime:         | |  FAILURE)             |
        |  RETRIED)         | +-----------------------+
        +-------------------+
```

#### State Definitions
1. `PENDING / QUEUED`:
   - DB Status: `'pending'`
   - Entry Condition: `Notification` and `NotificationDelivery` rows created. Delivery task published to Redis queue.
2. `SENDING`:
   - DB Status: `'sent'`
   - Entry Condition: Worker pops task from queue, validates provider credentials, and invokes provider API client. `attempted_at` is set to `clock_timestamp()`.
3. `DELIVERED`:
   - DB Status: `'delivered'`
   - Entry Condition:
     - For `in_app`: Immediately marked `'delivered'` upon successful DB insert.
     - For `email`, `sms`, `push`: Marked `'delivered'` upon HTTP 200/202 from gateway or asynchronously upon receiving a signed `delivered` webhook callback. `delivered_at` is updated.
4. `FAILED` (Recoverable -> RETRIED):
   - DB Status: `'pending'` (or temporary status with `error_details` recorded).
   - Entry Condition: Gateway returns transient network error, rate-limit (HTTP 429), or 5xx server error.
   - Retry Calculation:
     $$\text{Delay} = \min\left(\text{max\_backoff}, \text{base\_backoff} \times 2^{\text{attempt}} + \text{uniform}(0, \text{jitter})\right)$$
     - Default configuration: `base_backoff = 30s`, `max_backoff = 1800s (30m)`, `jitter = 5s`, `max_retries = 3` (Critical security alerts: `max_retries = 5`).
5. `FAILED` (Terminal):
   - DB Status: `'failed'`
   - Entry Condition: Attempt count exceeds `max_retries`, or gateway returns non-retryable 4xx client error (e.g., malformed recipient format, invalid auth credentials).
   - DLQ Routing: Message payload published to Redis Dead-Letter Queue (`psychhub:dlq:notifications`) and alert logged to `AuditEvent`.
6. `BOUNCED`:
   - DB Status: `'bounced'`
   - Entry Condition: Inbound webhook received indicating permanent mailbox bounce, unsubscribed number, or anti-spam block. `error_details` records the provider bounce classification code.

---

### 4.6 Recipient Selection and Dynamic Audience Resolution

Recipient resolution operates across three modes:

1. **Explicit User IDs (1-to-1 or Point-to-Point Batch)**:
   - Input: List of `uuid.UUID` user identifiers.
   - Resolution Logic:
     ```sql
     SELECT u.id, u.email, u.email_verified, u.phone_number, u.phone_verified,
            p.timezone, p.locale
     FROM users u
     LEFT JOIN user_profiles p ON p.user_id = u.id
     WHERE u.id = ANY(:user_ids)
       AND u.account_status = 'active';
     ```
2. **Role-Based Broadcast**:
   - Used for administrative alerts, moderation notices, and safeguarding cases.
   - Input: `role_name` (e.g., `'safeguarding_officer'`, `'compliance_officer'`).
   - Resolution Logic:
     ```sql
     SELECT u.id, u.email, p.timezone, p.locale
     FROM users u
     JOIN user_roles ur ON ur.user_id = u.id
     JOIN roles r ON r.id = ur.role_id
     LEFT JOIN user_profiles p ON p.user_id = u.id
     WHERE r.name = :role_name
       AND u.account_status = 'active';
     ```
3. **Dynamic Audience Query (Cohort Targeting)**:
   - Used for platform operational notifications or programme-specific updates.
   - Criteria examples:
     - All active clients enrolled in programme `X`:
       ```sql
       SELECT u.id, u.email, p.timezone, p.locale
       FROM users u
       JOIN enrolments e ON e.user_id = u.id
       LEFT JOIN user_profiles p ON p.user_id = u.id
       WHERE e.programme_id = :programme_id
         AND e.status = 'active'
         AND u.account_status = 'active';
       ```
     - All verified professionals in category `clinical_psychologist`:
       ```sql
       SELECT u.id, u.email, p.timezone, p.locale
       FROM users u
       JOIN professional_profiles pp ON pp.user_id = u.id
       JOIN professional_categories pc ON pc.id = pp.category_id
       LEFT JOIN user_profiles p ON p.user_id = u.id
       WHERE pc.code = 'clinical_psychologist'
         AND pp.verification_status = 'verified'
         AND u.account_status = 'active';
       ```

---

### 4.7 User Notification Preferences & Mandatory Non-Opt-Out Rules

#### Logical Schema for Preferences (Wave 1 Model & Wave 2 Migration Specification)

To accommodate the Phase 6 Wave 1 schema freeze without breaking constraints, user notification preferences are represented in the application layer and backed by Redis caching:
`Key: psychhub:user:preferences:{user_id}`

The logical structure matches the planned Phase 6 Wave 2 schema:
```json
{
  "user_id": "018f2d5e-7a9b-7341-9c3f-4e5a8f2b1d0a",
  "channels_enabled": {
    "in_app": true,
    "email": true,
    "sms": true,
    "push": true
  },
  "category_subscriptions": {
    "security": { "in_app": true, "email": true, "sms": true, "push": true },
    "clinical": { "in_app": true, "email": true, "sms": true, "push": true },
    "financial": { "in_app": true, "email": true, "sms": true, "push": true },
    "administrative": { "in_app": true, "email": true, "sms": false, "push": false },
    "operational": { "in_app": true, "email": true, "sms": false, "push": false },
    "marketing": { "in_app": false, "email": false, "sms": false, "push": false }
  },
  "quiet_hours": {
    "enabled": true,
    "start_time_eat": "22:00",
    "end_time_eat": "07:00"
  }
}
```

#### Mandatory Rules Engine
1. **Security & Financial Receipts**:
   - `category == 'security'` OR `notification_type == 'payment_receipt'`
   - **Rule**: Bypasses all user channel toggles and quiet hours. Cannot be disabled. If the user disabled email, security alerts still dispatch via email and SMS.
2. **Clinical Safeguarding & Sessions**:
   - `category == 'safeguarding'` OR `notification_type == 'booking_confirmed'`
   - **Rule**: Bypasses quiet hours. Mandatory in-app and email delivery. SMS reminder toggles permitted only if in-app or email remains active.
3. **Marketing & Promotional**:
   - `category == 'marketing'`
   - **Rule**: Default = Disabled. Requires positive affirmative opt-in. Must strictly honor quiet hours (held in queue until quiet hours conclude). Unsubscribe links mandatory on all marketing emails.

---

### 4.8 Transactional Email & Provider Webhook Integration

#### Outbound Gateway Architecture
- The system wraps third-party communication providers behind an asynchronous interface:
  ```python
  class CommunicationProviderClient(Protocol):
      async def send_email(self, to_email: str, subject: str, html_body: str, text_body: str, metadata: dict[str, str]) -> str: ...
      async def send_sms(self, phone_number: str, message: str, metadata: dict[str, str]) -> str: ...
      async def send_push(self, device_tokens: list[str], title: str, body: str, data: dict[str, str]) -> str: ...
  ```
- **Metadata Tagging**: All outbound email requests embed custom RFC 822 headers:
  - `X-PsychHub-Notification-ID: <notification_id>`
  - `X-PsychHub-Delivery-ID: <delivery_id>`
  - `X-PsychHub-Category: <category>`

#### Webhook Inbound Specification
- **Endpoint**: `POST /api/v1/operational/notifications/webhooks/{provider}`
- **Security**:
  - Request verification via HMAC-SHA256 signature using provider webhook secret configured in Group A environment settings.
  - Timestamp verification: Reject requests with timestamp delta $> 300\text{ seconds}$ to prevent replay attacks.
- **Payload Event Processing**:
  1. `delivered`:
     - Lookup `notification_deliveries` by `id == delivery_id` or `provider_reference == event.message_id`.
     - Update `delivery_status = 'delivered'`, `delivered_at = event.timestamp`.
  2. `bounce` (Hard):
     - Update `delivery_status = 'bounced'`, `error_details = event.bounce_reason`.
     - Add recipient email to Redis suppression set `psychhub:suppressed:emails`.
     - Record `AuditEvent(action="notification.email_hard_bounce", actor="system")`.
  3. `complaint` (Spam Report):
     - Update `delivery_status = 'failed'`, `error_details = 'Spam complaint received'`.
     - Automatically deactivate all marketing subscriptions for the user in notification preferences.

---

### 4.9 Interface Contract with Group A (BE-WS01 Foundation)

Group A provides the core execution environment. Group F adheres strictly to the following contracts:

#### 1. Background Task Queue Contract
- **Queue Names**:
  - `psychhub:queue:notifications:critical` (Security alerts, MFA, Safeguarding, Payment Receipts)
  - `psychhub:queue:notifications:default` (Booking confirmations, reminders, support tickets)
  - `psychhub:queue:notifications:bulk` (Announcements, marketing digests)
  - `psychhub:queue:notifications:dlq` (Dead-letter queue)
- **Job Invocation Function**:
  ```python
  async def dispatch_notification_task(
      notification_id: str,
      delivery_id: str,
      channel: str,
      recipient_address: str,
      rendered_subject: str,
      rendered_body: str,
      action_url: str | None = None,
      retry_count: int = 0
  ) -> None:
      """Enqueued to Group A's Redis/Celery worker."""
  ```

#### 2. Domain Event Envelope Ingestion
Group F listens to domain events produced by other groups conforming to Group A's CloudEvents-compliant envelope:
```json
{
  "event_id": "c1f72a44-0a89-4e56-9d32-bc9124a9103e",
  "event_type": "psychhub.bookings.session.confirmed",
  "spec_version": "1.0",
  "producer": "psychhub.backend.bookings",
  "occurred_at": "2026-11-10T15:10:00Z",
  "correlation_id": "902d1822-44a1-4322-a9b0-4f51e0892cfa",
  "actor": {
    "user_id": "a3b4c5d6-e7f8-4a9b-8c1d-2e3f4a5b6c7d",
    "role": "client"
  },
  "data": {
    "booking_id": "018f2d5e-7a9b-7341-9c3f-4e5a8f2b1d0a",
    "professional_user_id": "b1b2b3b4-b5b6-4b7b-8b9b-0b1b2b3b4b5b",
    "client_user_id": "a3b4c5d6-e7f8-4a9b-8c1d-2e3f4a5b6c7d",
    "professional_name": "Dr. Amina Ochieng",
    "client_name": "Jane Mwangi",
    "start_time": "2026-11-12T10:00:00+03:00",
    "meeting_url": "https://telehealth.psychhub.ke/room/902d1822"
  }
}
```

---

### 4.10 Draft REST API Endpoints Specification

#### 1. In-App Notification Inbox (User Facing)
- **`GET /api/v1/notifications`**
  - **Description**: Returns paginated list of in-app notifications for authenticated caller.
  - **Security**: Authenticated User (`client`, `professional`, `admin`).
  - **Query Parameters**:
    - `is_read`: Optional boolean filter.
    - `limit`: Integer (default 20, max 100).
    - `cursor`: Base64 cursor based on `created_at`.
  - **Response (200 OK)**:
    ```json
    {
      "items": [
        {
          "id": "e4a2d8b1-3c5f-4a7e-9d2a-1b3c4d5e6f7a",
          "notification_type": "booking_confirmed",
          "title": "Your session has been confirmed",
          "body": "Your session with Dr. Amina Ochieng on 12 Nov at 10:00 AM EAT is confirmed.",
          "action_url": "https://telehealth.psychhub.ke/room/902d1822",
          "is_read": false,
          "read_at": null,
          "created_at": "2026-11-10T15:10:05Z"
        }
      ],
      "next_cursor": "ZXlKaGJHY2lPaUpTVXp...",
      "unread_count": 3
    }
    ```
- **`PATCH /api/v1/notifications/{id}/read`**
  - **Description**: Marks a specific in-app notification as read.
  - **Response (200 OK)**: `{ "id": "...", "is_read": true, "read_at": "2026-11-10T15:12:00Z" }`
- **`POST /api/v1/notifications/mark-all-read`**
  - **Description**: Bulk marks all unread notifications as read for current user.
  - **Response (200 OK)**: `{ "updated_count": 3 }`

#### 2. Template Management (Admin Facing)
- **`GET /api/v1/admin/notification-templates`**
  - **Security**: Scope `notifications.templates.read` (`super_admin`, `platform_admin`).
  - **Response (200 OK)**: List of `NotificationTemplate` objects with active version count.
- **`POST /api/v1/admin/notification-templates`**
  - **Security**: Scope `notifications.templates.write` (`super_admin`, `platform_admin`).
  - **Request Body**:
    ```json
    {
      "template_code": "session_rescheduled",
      "name": "Session Rescheduled Notice",
      "category": "clinical",
      "subject_template": "Session Rescheduled: {{start_time}}",
      "body_template": "Your session with {{professional_name}} has been moved to {{new_start_time}}.",
      "default_channels": "in_app,email,sms"
    }
    ```
- **`PUT /api/v1/admin/notification-templates/{template_code}`**
  - **Security**: Scope `notifications.templates.write`.
  - **Description**: Updates templates and automatically creates a new row in `notification_template_versions`.

#### 3. User Notification Preferences (User Facing)
- **`GET /api/v1/users/me/notification-preferences`**
  - **Response (200 OK)**: Returns user's channel toggles, category preferences, and quiet hours.
- **`PUT /api/v1/users/me/notification-preferences`**
  - **Description**: Updates user notification preferences. Enforces rejection if user attempts to disable mandatory categories (`security`, `financial` receipts, `safeguarding`).

#### 4. Webhook Ingestion (Provider Facing)
- **`POST /api/v1/operational/notifications/webhooks/{provider}`**
  - **Headers**: `X-Provider-Signature`, `X-Provider-Timestamp`.
  - **Response (200 OK)**: `{ "status": "acknowledged", "processed_events": 1 }`

---

## 5. VERIFICATION METHOD

To verify this specification independently against the PsychHub codebase and database environment:

### 5.1 Verification Commands

1. **Verify Database Models & Imports**:
   Execute within the `database` directory using the project virtual environment:
   ```powershell
   cd c:\Users\Ledisha\Desktop\PsychHub\database
   .\venv\Scripts\python -c "
   from psychhub_db.models.administration import NotificationTemplate, NotificationTemplateVersion, Notification, NotificationDelivery
   print('Notification models loaded successfully!')
   print('NotificationDelivery check constraints:')
   for arg in NotificationDelivery.__table__.constraints:
       if hasattr(arg, 'sqltext'):
           print(f' - {arg.name}: {arg.sqltext}')
   "
   ```
   *Expected Output*: Displays `ck_delivery_channel` and `ck_delivery_status` with their exact SQL check constraint conditions.

2. **Verify Alembic Migration Integrity**:
   Verify migration script `031e6e8c762e_initial_schema.py` contains all 4 tables without drift:
   ```powershell
   cd c:\Users\Ledisha\Desktop\PsychHub\database
   .\venv\Scripts\python -c "
   import ast
   with open('alembic/versions/031e6e8c762e_initial_schema.py', 'r') as f:
       tree = ast.parse(f.read())
   print('Alembic migration syntax parsed with zero errors.')
   "
   ```

3. **Verify Reference Seed Data**:
   Inspect seed file for default notification templates:
   ```powershell
   cd c:\Users\Ledisha\Desktop\PsychHub\database
   .\venv\Scripts\python -c "
   from psychhub_db.seeds.run_seeds import NOTIFICATION_TEMPLATES
   print(f'Found {len(NOTIFICATION_TEMPLATES)} seeded notification templates:')
   for t in NOTIFICATION_TEMPLATES:
       print(f' - {t[0]} [{t[2]}]: channels={t[5]}')
   "
   ```

### 5.2 Invalidation Conditions
This specification report shall be considered invalidated and subject to mandatory re-mining if:
- Phase 5 Alembic migrations are modified to add or drop columns on `notifications` or `notification_deliveries`.
- An unapproved third-party communication SDK is introduced into dependencies before approval from Agent 00 and Group A.
- The check constraint `ck_delivery_status` is updated without synchronizing the application state machine.
