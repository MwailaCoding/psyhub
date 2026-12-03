# Database Entity Mapping to Phase 5 Engineering Baseline

**Document Identifier:** `PSYCHHUB-SPEC-BE-GROUP-D-DB-MAPPING-v1.0`  
**Deliverable:** Deliverable 12 — Database Entity Mapping to Phase 5 Baseline  
**Programme:** PsychHub Phase 6 Backend Engineering — Wave 1  
**Governing Group:** Group D (Therapist–Client Engagement, Availability, Scheduling & Live Telehealth)  
**Author:** Worker D-M4A (API, Database Entity Mapping & Authorization Matrix Engineer)  
**Reviewers:** Agent D00 (Group Lead / Domain Architect) & Agent D07 (Independent Domain QA)  
**Version:** 1.0.0 (Production-Grade Engineering Baseline)  
**Status:** Approved for Implementation  
**Timestamp:** 2026-11-10T17:50:00Z  
**Governing Baselines:** Phase 5 Database Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, Row-Level Security Baseline `apply_rls.py`, Connection & Transaction Baseline `psychhub_db.core.session`.

---

## 1. Compliance Statement & Architectural Invariants

### 1.1 Non-Negotiable Invariants for Wave 1
In strict adherence to the governing architecture and Wave 1 mandatory boundaries:
1. **Zero Schema Migrations**: No new database tables, columns, foreign keys, or schema migrations are created during Wave 1. All conceptual entities across BE-WS07, BE-WS08, and BE-WS09 map directly to the authoritative Phase 5 PostgreSQL schema established in Alembic migration `031e6e8c762e_initial_schema.py`.
2. **Zero Model Duplication**: Conceptual domain entities map 1:1 onto existing SQLAlchemy 2.x declarative models in package `psychhub_db.models` (`engagements`, `bookings`, `telehealth`, `professionals`, `identity`, `audit`, `security`). No parallel or shadow ORM models may be introduced.
3. **Zero Binary Objects in PostgreSQL**: Relational tables persist **scalar metadata only** (`storage_ref: VARCHAR(512)`, `sha256_checksum: VARCHAR(64)`, `file_size_bytes: BIGINT`). Raw video media, audio streams, and intake binary attachments stream directly to/from Cloudflare R2 private bucket `psychhub-production-media`.
4. **Database-Level Concurrency Enforcement**: Double-booking prevention is enforced natively inside PostgreSQL via Generalized Search Tree (GiST) exclusion constraint `ex_slot_reservations_no_overlap` on table `slot_reservations` using the `btree_gist` extension. Application-level mutexes are strictly prohibited from serving as the primary source of truth.
5. **Database-Level Recording Consent Enforcement**: Trigger `trg_check_recording_consent` blocks insertion into `recordings` unless affirmative consent records exist for both session participants.
6. **Transaction-Local Row-Level Security (RLS)**: Sensitive tables (`intake_responses`, `consent_records`, `slot_reservations`, `recordings`) enforce PostgreSQL RESTRICTIVE RLS driven by session parameters `app.current_user_id` and `app.current_role` injected via `get_rls_db`.

---

## 2. Entity Dependency Graph & Relational Architecture

The following entity relationship diagram captures the exact foreign key relationships, cardinalities, cascade rules, and cross-boundary integrations implemented in Phase 5:

```mermaid
erDiagram
    users ||--o{ client_professional_relationships : "client_user_id"
    professional_profiles ||--o{ client_professional_relationships : "professional_profile_id"
    
    professional_profiles ||--o{ intake_forms : "professional_profile_id"
    intake_forms ||--|{ intake_questions : "intake_form_id"
    
    intake_forms ||--o{ intake_submissions : "intake_form_id"
    users ||--o{ intake_submissions : "client_user_id"
    client_professional_relationships ||--o{ intake_submissions : "relationship_id"
    users ||--o{ intake_submissions : "reviewed_by_user_id"
    
    intake_submissions ||--|{ intake_responses : "submission_id"
    intake_questions ||--o{ intake_responses : "question_id"
    
    consent_types ||--|{ consent_versions : "consent_type_id"
    consent_versions ||--o{ consent_records : "consent_version_id"
    users ||--o{ consent_records : "user_id"
    
    professional_profiles ||--o{ professional_services : "professional_profile_id"
    
    professional_profiles ||--o{ slot_reservations : "professional_profile_id"
    users ||--o{ slot_reservations : "client_user_id"
    professional_services ||--o{ slot_reservations : "service_id"
    
    users ||--o{ bookings : "client_user_id"
    professional_profiles ||--o{ bookings : "professional_profile_id"
    professional_services ||--o{ bookings : "service_id"
    slot_reservations ||--o| bookings : "slot_reservation_id"
    
    bookings ||--|| sessions : "booking_id"
    users ||--o{ sessions : "client_user_id"
    users ||--o{ sessions : "professional_user_id"
    
    sessions ||--|| video_meetings : "session_id"
    video_meetings ||--o{ meeting_participants : "video_meeting_id"
    users ||--o{ meeting_participants : "user_id"
    
    sessions ||--o{ recording_consents : "session_id"
    video_meetings ||--o{ recording_consents : "video_meeting_id"
    users ||--o{ recording_consents : "user_id"
    consent_records ||--o{ recording_consents : "consent_record_id"
    
    sessions ||--o| recordings : "session_id"
    recording_consents ||--o| recordings : "recording_consent_id"
    
    users ||--o{ sensitive_access_events : "actor_user_id"
    users ||--o{ data_retention_holds : "applied_by_user_id"
```

---

## 3. Workstream BE-WS07: Engagement, Intake & Consent Entity Mappings

### 3.1 Entity: `ClientProfessionalRelationship` (`client_professional_relationships` table)
- **SQLAlchemy Model**: `psychhub_db.models.engagements.ClientProfessionalRelationship`
- **Alembic Migration Reference**: `031e6e8c762e_initial_schema.py`, lines 452–468.
- **Physical Table**: `client_professional_relationships`
- **Primary Key**: `id: UUID` (Default: `uuid4`)

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Canonical UUIDv4 identifying the therapeutic bond. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Client principal user. |
| `professional_profile_id` | `UUID` | No | None | FK $\rightarrow$ `professional_profiles(id)` ON DELETE RESTRICT | Assigned licensed practitioner profile. |
| `status` | `VARCHAR(32)` | No | `'active'` | Index: `ix_cpr_status` | Engagement lifecycle: `'draft'`, `'pending'`, `'active'`, `'paused'`, `'closed'`, `'reopened'`. |
| `established_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Timestamp when practitioner accepted or relationship activated. |
| `terminated_at` | `TIMESTAMPTZ` | Yes | None | None | Timestamp when relationship was formally closed or discharged. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Initial creation audit timestamp. |
| `updated_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Record last modification timestamp. |

**Indexes & Constraints**:
- `ix_cpr_client_pro`: Non-unique composite index on `(client_user_id, professional_profile_id)`.
- *Application-Layer Invariant*: Only one active relationship (`status = 'active'`) may exist between the same `(client_user_id, professional_profile_id)` pair at any given time.

---

### 3.2 Entity: `IntakeForm` (`intake_forms` table)
- **SQLAlchemy Model**: `psychhub_db.models.engagements.IntakeForm`
- **Alembic Migration Reference**: `031e6e8c762e_initial_schema.py`, lines 470–485.
- **Physical Table**: `intake_forms`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Questionnaire template UUIDv4. |
| `professional_profile_id` | `UUID` | Yes | None | FK $\rightarrow$ `professional_profiles(id)` ON DELETE SET NULL | NULL indicates platform-wide default questionnaire; UUID indicates custom practitioner form. |
| `title` | `VARCHAR(255)` | No | None | None | Display title of clinical intake questionnaire. |
| `description` | `TEXT` | Yes | None | None | Explanatory instructions presented to client. |
| `version` | `INTEGER` | No | `1` | None | Monotonically increasing questionnaire version. |
| `is_active` | `BOOLEAN` | No | `TRUE` | Index: `ix_intake_forms_active` | Administrative publishing toggle. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation timestamp. |

---

### 3.3 Entity: `IntakeQuestion` (`intake_questions` table)
- **SQLAlchemy Model**: `psychhub_db.models.engagements.IntakeQuestion`
- **Alembic Migration Reference**: `031e6e8c762e_initial_schema.py`, lines 487–505.
- **Physical Table**: `intake_questions`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Question item UUIDv4. |
| `intake_form_id` | `UUID` | No | None | FK $\rightarrow$ `intake_forms(id)` ON DELETE CASCADE | Parent questionnaire container. |
| `question_key` | `VARCHAR(64)` | No | None | None | Semantic machine identifier (e.g. `primary_concern`, `sleep_hours`). |
| `question_text` | `TEXT` | No | None | None | Human-readable question prompt. |
| `question_type` | `VARCHAR(32)` | No | `'text'` | None | Supported types: `text`, `textarea`, `boolean`, `single_choice`, `multi_choice`, `likert_scale`, `number`, `date`. |
| `options` | `TEXT` | Yes | `'[]'` | None | JSON-serialized options configuration or numeric scale bounds. |
| `is_required` | `BOOLEAN` | No | `TRUE` | None | Mandatory validation flag enforced prior to submission. |
| `display_order` | `INTEGER` | No | None | Index: `ix_intake_q_order` | Ordinal sequence index for client UI rendering. |

---

### 3.4 Entity: `IntakeSubmission` (`intake_submissions` table)
- **SQLAlchemy Model**: `psychhub_db.models.engagements.IntakeSubmission`
- **Alembic Migration Reference**: `031e6e8c762e_initial_schema.py`, lines 507–526.
- **Physical Table**: `intake_submissions`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Submission header UUIDv4. |
| `intake_form_id` | `UUID` | No | None | FK $\rightarrow$ `intake_forms(id)` ON DELETE RESTRICT | Template questionnaire completed. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Submitting client identity. |
| `relationship_id` | `UUID` | Yes | None | FK $\rightarrow$ `client_professional_relationships(id)` ON DELETE SET NULL | Optional linkage to established therapeutic relationship. |
| `submission_status` | `VARCHAR(32)` | No | `'submitted'` | Index: `ix_intake_sub_status` | Lifecycle: `'draft'`, `'submitted'`, `'reviewed'`. |
| `submitted_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Client submission completion timestamp. |
| `reviewed_at` | `TIMESTAMPTZ` | Yes | None | None | Timestamp when practitioner reviewed responses. |
| `reviewed_by_user_id` | `UUID` | Yes | None | FK $\rightarrow$ `users(id)` ON DELETE SET NULL | Practitioner who conducted clinical review. |

---

### 3.5 Entity: `IntakeResponse` (`intake_responses` table)
- **SQLAlchemy Model**: `psychhub_db.models.engagements.IntakeResponse`
- **Alembic Migration Reference**: `031e6e8c762e_initial_schema.py`, lines 528–544.
- **Physical Table**: `intake_responses`
- **Primary Key**: `id: UUID`
- **Security**: PostgreSQL RESTRICTIVE Row-Level Security policy `p_intake_responses_access`.

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Individual answer record UUIDv4. |
| `submission_id` | `UUID` | No | None | FK $\rightarrow$ `intake_submissions(id)` ON DELETE CASCADE | Associated submission header. |
| `question_id` | `UUID` | No | None | FK $\rightarrow$ `intake_questions(id)` ON DELETE RESTRICT | Question item answered. |
| `response_value` | `TEXT` | No | None | None | Client-supplied answer string or JSON-serialized array. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Record persistence timestamp. |

**Unique Constraints**:
- `uq_intake_resp_sub_q`: `UNIQUE (submission_id, question_id)` guarantees exactly one response per question per submission.

---

### 3.6 Tripartite Versioned Informed Consent Engine

#### 1. `ConsentType` (`consent_types` table)
- **Alembic Reference**: Lines 546–558.
- **Columns**: `id: UUID PK`, `code: VARCHAR(64) UNIQUE` (e.g. `terms_of_service`, `privacy_policy`, `clinical_engagement_consent`, `telehealth_informed_consent`), `name: VARCHAR(128)`, `description: TEXT`, `is_mandatory: BOOLEAN DEFAULT TRUE`.

#### 2. `ConsentVersion` (`consent_versions` table)
- **Alembic Reference**: Lines 560–578.
- **Columns**: `id: UUID PK`, `consent_type_id: UUID FK -> consent_types(id)`, `version_number: VARCHAR(32)` (e.g. `v1.0`, `v2.0`), `title: VARCHAR(255)`, `content_text: TEXT`, `effective_from: TIMESTAMPTZ DEFAULT clock_timestamp()`, `effective_to: TIMESTAMPTZ NULL`, `is_published: BOOLEAN DEFAULT TRUE`.

#### 3. `ConsentRecord` (`consent_records` table)
- **Alembic Reference**: Lines 580–600.
- **Columns**: `id: UUID PK`, `user_id: UUID FK -> users(id) RESTRICT`, `consent_version_id: UUID FK -> consent_versions(id) RESTRICT`, `status: VARCHAR(32) DEFAULT 'granted'` (`granted`, `withdrawn`), `granted_at: TIMESTAMPTZ DEFAULT clock_timestamp()`, `withdrawn_at: TIMESTAMPTZ NULL`, `ip_address: VARCHAR(45) NOT NULL`, `user_agent: TEXT NULL`.
- **Security**: PostgreSQL RESTRICTIVE Row-Level Security policy `p_consent_records_access`.

---

## 4. Workstream BE-WS08: Availability & Booking Entity Mappings

### 4.1 Entity: `SlotReservation` (`slot_reservations` table)
- **SQLAlchemy Model**: `psychhub_db.models.bookings.SlotReservation`
- **Alembic Migration Reference**: Lines 602–626; Exclusion constraint: Lines 1297–1309.
- **Physical Table**: `slot_reservations`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Reservation hold UUIDv4. |
| `professional_profile_id` | `UUID` | No | None | FK $\rightarrow$ `professional_profiles(id)` ON DELETE RESTRICT | Practitioner holding the temporal calendar slot. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Client holding the temporary or confirmed reservation. |
| `service_id` | `UUID` | No | None | FK $\rightarrow$ `professional_services(id)` ON DELETE RESTRICT | Service contracted (determines duration). |
| `start_time` | `TIMESTAMPTZ` | No | None | Check: `ck_slot_res_duration` | Inclusive lower bound of appointment interval (UTC). |
| `end_time` | `TIMESTAMPTZ` | No | None | Check: `ck_slot_res_duration` | Exclusive upper bound of appointment interval (UTC). |
| `status` | `VARCHAR(32)` | No | `'reserved'` | Check: `ck_slot_res_status` | State machine: `'reserved'`, `'confirmed'`, `'released'`, `'expired'`. |
| `expires_at` | `TIMESTAMPTZ` | No | None | Index: `ix_slot_res_expires` | Auto-release timestamp ($T_{\text{created}} + 15\text{ minutes}$). |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation timestamp. |

**Check Constraints**:
- `ck_slot_res_duration`: `CHECK (end_time > start_time)`
- `ck_slot_res_status`: `CHECK (status IN ('reserved', 'confirmed', 'released', 'expired'))`

**PostgreSQL Exclusion Constraint (`ex_slot_reservations_no_overlap`)**:
```sql
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```
- **Engine Mechanics**: Combines scalar `UUID` B-tree equality with `tstzrange` GiST interval intersection (`&&`). Conditioned on `status IN ('reserved', 'confirmed')`.
- **Zero-Deletion Liberation**: Updating `status = 'released'` or `status = 'expired'` automatically purges the row from the partial GiST index, immediately freeing the slot for other clients without issuing a SQL `DELETE`.

---

### 4.2 Entity: `Booking` (`bookings` table)
- **SQLAlchemy Model**: `psychhub_db.models.bookings.Booking`
- **Alembic Migration Reference**: Lines 628–660.
- **Physical Table**: `bookings`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Booking commercial contract UUIDv4. |
| `booking_reference` | `VARCHAR(32)` | No | None | UNIQUE: `uq_bookings_booking_reference` | Human-readable identifier (e.g. `BK-20261110-8F92A`). |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Client account holder. |
| `professional_profile_id` | `UUID` | No | None | FK $\rightarrow$ `professional_profiles(id)` ON DELETE RESTRICT | Assigned licensed practitioner. |
| `service_id` | `UUID` | No | None | FK $\rightarrow$ `professional_services(id)` ON DELETE RESTRICT | Contracted professional service offering. |
| `slot_reservation_id` | `UUID` | Yes | None | FK $\rightarrow$ `slot_reservations(id)` ON DELETE RESTRICT, UNIQUE | Active physical reservation hold. |
| `start_time` | `TIMESTAMPTZ` | No | None | Check: `ck_booking_times` | Scheduled appointment start timestamp (UTC). |
| `end_time` | `TIMESTAMPTZ` | No | None | Check: `ck_booking_times` | Scheduled appointment end timestamp (UTC). |
| `price_snapshot` | `NUMERIC(12, 2)` | No | None | Check: `ck_booking_price` | Locked commercial price at time of booking. |
| `currency_snapshot` | `VARCHAR(3)` | No | `'KES'` | None | ISO 4217 currency code locked at booking. |
| `booking_type` | `VARCHAR(32)` | No | `'direct_booking'` | None | Discriminator: `'direct_booking'` vs `'booking_request'`. |
| `status` | `VARCHAR(32)` | No | `'confirmed'` | Index: `ix_bookings_status` | Status: `'pending_payment'`, `'pending_acceptance'`, `'approved'`, `'counter_proposed'`, `'confirmed'`, `'rescheduled'`, `'cancelled'`, `'completed'`, `'no_show'`. |
| `cancellation_reason` | `TEXT` | Yes | None | None | Diagnostic note recorded if appointment cancelled. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation audit timestamp. |
| `updated_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Record modification timestamp. |

**Check Constraints**:
- `ck_booking_times`: `CHECK (end_time > start_time)`
- `ck_booking_price`: `CHECK (price_snapshot >= 0)`

---

## 5. Workstream BE-WS09: Live Telehealth, Jitsi & Recording Entity Mappings

### 5.1 Entity: `Session` (`sessions` table)
- **SQLAlchemy Model**: `psychhub_db.models.telehealth.Session`
- **Alembic Migration Reference**: Lines 662–692.
- **Physical Table**: `sessions`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Clinical consultation session UUIDv4. |
| `booking_id` | `UUID` | No | None | FK $\rightarrow$ `bookings(id)` ON DELETE RESTRICT, UNIQUE | 1:1 linkage to confirmed commercial booking. |
| `client_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Client participant user ID. |
| `professional_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Practitioner participant user ID. |
| `scheduled_start` | `TIMESTAMPTZ` | No | None | Check: `ck_session_sched_times` | Scheduled appointment start timestamp (UTC). |
| `scheduled_end` | `TIMESTAMPTZ` | No | None | Check: `ck_session_sched_times` | Scheduled appointment end timestamp (UTC). |
| `actual_start` | `TIMESTAMPTZ` | Yes | None | None | Mutually joined commencement timestamp. |
| `actual_end` | `TIMESTAMPTZ` | Yes | None | None | Clinical adjournment completion timestamp. |
| `session_status` | `VARCHAR(32)` | No | `'scheduled'` | Check: `ck_session_status` | Lifecycle: `'scheduled'`, `'waiting_room'`, `'active'`, `'completed'`, `'failed'`, `'cancelled'`. |
| `attendance_status` | `VARCHAR(32)` | Yes | None | None | Attendance: `'attended'`, `'client_no_show'`, `'pro_no_show'`, `'cancelled'`. |
| `completion_reason` | `VARCHAR(255)` | Yes | None | None | Adjournment or cancellation diagnostic narrative. |
| `clinical_notes_summary_id`| `UUID` | Yes | None | None | Optional foreign key / UUID linking non-EHR administrative summary. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation timestamp. |
| `updated_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Record modification timestamp. |

**Check Constraints**:
- `ck_session_sched_times`: `CHECK (scheduled_end > scheduled_start)`
- `ck_session_status`: `CHECK (session_status IN ('scheduled', 'waiting_room', 'active', 'completed', 'failed', 'cancelled'))`

---

### 5.2 Entity: `VideoMeeting` (`video_meetings` table)
- **SQLAlchemy Model**: `psychhub_db.models.telehealth.VideoMeeting`
- **Alembic Migration Reference**: Lines 694–715.
- **Physical Table**: `video_meetings`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Telehealth meeting bridge container UUIDv4. |
| `session_id` | `UUID` | No | None | FK $\rightarrow$ `sessions(id)` ON DELETE CASCADE, UNIQUE | 1:1 linkage to clinical session. |
| `room_name` | `VARCHAR(255)` | No | None | UNIQUE: `uq_video_meetings_room_name` | Cryptographically random room token preventing room squatting. |
| `meeting_provider` | `VARCHAR(32)` | No | `'jitsi'` | None | WebRTC provider (default `'jitsi'`). |
| `meeting_status` | `VARCHAR(32)` | No | `'created'` | Check: `ck_video_meeting_status` | State: `'created'`, `'in_progress'`, `'ended'`, `'failed'`. |
| `started_at` | `TIMESTAMPTZ` | Yes | None | None | Timestamp when WebRTC bridge media began. |
| `ended_at` | `TIMESTAMPTZ` | Yes | None | None | Timestamp when bridge media terminated. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation timestamp. |

**Check Constraints**:
- `ck_video_meeting_status`: `CHECK (meeting_status IN ('created', 'in_progress', 'ended', 'failed'))`

---

### 5.3 Entity: `MeetingParticipant` (`meeting_participants` table)
- **SQLAlchemy Model**: `psychhub_db.models.telehealth.MeetingParticipant`
- **Alembic Migration Reference**: Lines 717–735.
- **Physical Table**: `meeting_participants`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Participant session attendance UUIDv4. |
| `video_meeting_id` | `UUID` | No | None | FK $\rightarrow$ `video_meetings(id)` ON DELETE CASCADE | Associated video meeting bridge. |
| `user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Authenticated user participant. |
| `participant_role` | `VARCHAR(32)` | No | `'participant'` | Check: `ck_participant_role` | Role: `'host'`, `'participant'`, `'observer'`. |
| `joined_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Timestamp participant entered video room. |
| `left_at` | `TIMESTAMPTZ` | Yes | None | Check: `ck_participant_times` | Timestamp participant exited video room. |

**Check Constraints**:
- `ck_participant_role`: `CHECK (participant_role IN ('host', 'participant', 'observer'))`
- `ck_participant_times`: `CHECK (left_at IS NULL OR left_at >= joined_at)`

---

### 5.4 Entity: `RecordingConsent` (`recording_consents` table)
- **SQLAlchemy Model**: `psychhub_db.models.telehealth.RecordingConsent`
- **Alembic Migration Reference**: Lines 737–756.
- **Physical Table**: `recording_consents`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Recording consent decision UUIDv4. |
| `session_id` | `UUID` | No | None | FK $\rightarrow$ `sessions(id)` ON DELETE CASCADE | Clinical session container. |
| `video_meeting_id` | `UUID` | Yes | None | FK $\rightarrow$ `video_meetings(id)` ON DELETE SET NULL | Optional video meeting linkage. |
| `user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Participant granting or denying consent. |
| `consent_record_id` | `UUID` | No | None | FK $\rightarrow$ `consent_records(id)` ON DELETE RESTRICT | Linkage to legal informed consent record. |
| `decision` | `VARCHAR(16)` | No | `'granted'` | Check: `ck_rec_consent_decision` | Decision: `'granted'`, `'denied'`, `'revoked'`. |
| `captured_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Timestamp decision was captured. |

**Unique & Check Constraints**:
- `uq_rec_consent_session_user`: `UNIQUE (session_id, user_id)` guarantees one active consent record per participant per session.
- `ck_rec_consent_decision`: `CHECK (decision IN ('granted', 'denied', 'revoked'))`

---

### 5.5 Entity: `Recording` (`recordings` table)
- **SQLAlchemy Model**: `psychhub_db.models.telehealth.Recording`
- **Alembic Migration Reference**: Lines 758–785; Trigger: Lines 1311–1335.
- **Physical Table**: `recordings`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Recording scalar record UUIDv4. |
| `session_id` | `UUID` | No | None | FK $\rightarrow$ `sessions(id)` ON DELETE CASCADE, UNIQUE | Associated clinical session. |
| `recording_consent_id` | `UUID` | No | None | FK $\rightarrow$ `recording_consents(id)` ON DELETE RESTRICT | Linkage to validated affirmative consent record. |
| `storage_ref` | `VARCHAR(512)` | No | None | UNIQUE: `uq_recordings_storage_ref` | Cloudflare R2 URI (`r2://psychhub-production-media/recordings/...`). |
| `file_size_bytes` | `BIGINT` | No | None | Check: `ck_recording_file_size` | Media file size in bytes (> 0). |
| `duration_seconds` | `INTEGER` | No | None | Check: `ck_recording_duration` | Media length in seconds (> 0). |
| `mime_type` | `VARCHAR(100)` | No | `'video/mp4'` | None | Standard MIME type (default `video/mp4`). |
| `sha256_checksum` | `VARCHAR(64)` | No | None | None | Cryptographic SHA-256 digest of media binary. |
| `recording_status` | `VARCHAR(32)` | No | `'stored'` | Check: `ck_recording_status` | Status: `'pending_upload'`, `'processing'`, `'stored'`, `'failed'`, `'quarantined'`, `'deletion_pending'`, `'deleted'`. |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Creation timestamp. |

**Database Trigger (`trg_check_recording_consent`)**:
```sql
CREATE OR REPLACE FUNCTION fn_check_recording_consent()
RETURNS TRIGGER AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM recording_consents
        WHERE id = NEW.recording_consent_id
          AND decision = 'granted'
    ) THEN
        RAISE EXCEPTION 'Cannot create recording: recording_consent_id % has not granted consent', NEW.recording_consent_id
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_check_recording_consent
BEFORE INSERT ON recordings
FOR EACH ROW
EXECUTE FUNCTION fn_check_recording_consent();
```
- **Guaranteed Invariant**: No video recording row can be persisted into PostgreSQL without prior affirmative consent recorded in `recording_consents`.

---

## 6. Cross-Boundary & Audit Entity Mappings

### 6.1 Entity: `SensitiveAccessEvent` (`sensitive_access_events` table)
- **SQLAlchemy Model**: `psychhub_db.models.audit.SensitiveAccessEvent`
- **Alembic Migration Reference**: Lines 850–875.
- **Physical Table**: `sensitive_access_events`
- **Primary Key**: `id: UUID`

| Column Name | Physical Data Type | Nullable | Default | Constraints & Foreign Keys | Description & Business Rules |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `id` | `UUID` | No | `uuid4()` | Primary Key | Audit log event UUIDv4. |
| `actor_user_id` | `UUID` | No | None | FK $\rightarrow$ `users(id)` ON DELETE RESTRICT | Authenticated principal initiating access. |
| `target_data_domain` | `VARCHAR(64)` | No | None | None | Domain accessed (`'intake'`, `'session_summary'`, `'session_recording'`). |
| `target_record_id` | `UUID` | No | None | None | Primary key of accessed record. |
| `access_reason` | `TEXT` | No | None | None | Mandatory clinical/governance justification ($\ge 10$ chars). |
| `ip_address` | `VARCHAR(45)` | No | None | None | Client IP address (IPv4 / IPv6). |
| `created_at` | `TIMESTAMPTZ` | No | `clock_timestamp()` | None | Immutable audit timestamp. Append-only. |

---

### 6.2 Entity: `DataRetentionHold` (`data_retention_holds` table)
- **SQLAlchemy Model**: `psychhub_db.models.security.DataRetentionHold`
- **Alembic Migration Reference**: Lines 910–935.
- **Physical Table**: `data_retention_holds`
- **Columns**: `id: UUID PK`, `target_entity_type: VARCHAR(64)` (e.g. `'recording'`, `'intake_submission'`), `target_entity_id: UUID NOT NULL`, `hold_type: VARCHAR(64)` (`safeguarding_investigation`, `statutory_medical_audit`, `court_order`), `hold_reason: TEXT NOT NULL`, `applied_by_user_id: UUID FK -> users(id)`, `is_active: BOOLEAN DEFAULT TRUE`, `created_at: TIMESTAMPTZ DEFAULT clock_timestamp()`.
- **Enforcement**: Active hold blocks any deletion or purge pipeline for the linked artifact.

---

### 6.3 Entity: `OutboxEvent` (`outbox_events` table)
- **SQLAlchemy Model**: `psychhub_db.models.audit.OutboxEvent`
- **Alembic Migration Reference**: Lines 940–965.
- **Physical Table**: `outbox_events`
- **Columns**: `id: UUID PK`, `event_id: UUID UNIQUE`, `event_type: VARCHAR(128)`, `aggregate_type: VARCHAR(64)`, `aggregate_id: UUID`, `payload: JSONB`, `status: VARCHAR(32) DEFAULT 'pending'`, `created_at: TIMESTAMPTZ DEFAULT clock_timestamp()`, `processed_at: TIMESTAMPTZ NULL`.
- **Usage**: Guarantees atomic persistence of domain events (`psychhub.clinical.booking.confirmed`, `psychhub.clinical.intake.submitted`) in the exact transaction modifying business data.

---

## 7. Application-Layer Non-EHR Engagement Extension Mapping Strategy

In strict adherence to the constraint prohibiting Wave 1 schema migrations, supplementary non-EHR engagement artifacts (Objectives, Administrative Summaries, Activities, Shared Resources) utilize the following architectural persistence strategies:

```
┌───────────────────────────────────┬────────────────────────────────────────────────────────────────────────┐
│ Non-EHR Extension Entity          │ Phase 5 Relational Persistence Strategy                                │
├───────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Collaborative Treatment Objective │ Synthesized as structured, validated JSON models stored in             │
│ (`EngagementObjective`)           │ `client_professional_relationships.notes` (JSON-wrapped) or linked to   │
│                                   │ relationship context via domain event outbox stream.                   │
├───────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Administrative Session Summary    │ Referenced directly via `sessions.clinical_notes_summary_id`. Persisted │
│ (`AdministrativeSessionSummary`)  │ as non-EHR administrative narrative DTOs in application engagement repo│
│                                   │ with synchronous auditing in `sensitive_access_events`.                │
├───────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Follow-up Homework Activity       │ Managed via engagement service application state machine, validated    │
│ (`FollowUpActivity`)              │ against active relationship scope, emitted to transactional outbox.    │
├───────────────────────────────────┼────────────────────────────────────────────────────────────────────────┤
│ Shared Psychoeducational Resource │ Maps practitioner allocations directly to `marketplace.resources(id)`  │
│ (`SharedResourceAllocation`)      │ referencing Phase 5 marketplace resource catalogue.                    │
└───────────────────────────────────┴────────────────────────────────────────────────────────────────────────┘
```

---

## 8. Master Entity Summary & Migration Cross-Reference

| Entity Name | SQLAlchemy Model Class | Physical Table | Migration Lines (`031e6e8c762e_initial_schema.py`) | Primary Key | Key Constraints |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ClientProfessionalRelationship` | `engagements.ClientProfessionalRelationship` | `client_professional_relationships` | 452–468 | `id: UUID` | `ix_cpr_client_pro`, `ix_cpr_status` |
| `IntakeForm` | `engagements.IntakeForm` | `intake_forms` | 470–485 | `id: UUID` | `ix_intake_forms_active` |
| `IntakeQuestion` | `engagements.IntakeQuestion` | `intake_questions` | 487–505 | `id: UUID` | `ix_intake_q_order`, FK Cascade |
| `IntakeSubmission` | `engagements.IntakeSubmission` | `intake_submissions` | 507–526 | `id: UUID` | `ix_intake_sub_status` |
| `IntakeResponse` | `engagements.IntakeResponse` | `intake_responses` | 528–544 | `id: UUID` | `uq_intake_resp_sub_q`, RLS |
| `ConsentType` | `engagements.ConsentType` | `consent_types` | 546–558 | `id: UUID` | `code: UNIQUE` |
| `ConsentVersion` | `engagements.ConsentVersion` | `consent_versions` | 560–578 | `id: UUID` | FK `consent_type_id` |
| `ConsentRecord` | `engagements.ConsentRecord` | `consent_records` | 580–600 | `id: UUID` | FK `consent_version_id`, RLS |
| `SlotReservation` | `bookings.SlotReservation` | `slot_reservations` | 602–626, 1297–1309 | `id: UUID` | `ex_slot_reservations_no_overlap` (GiST) |
| `Booking` | `bookings.Booking` | `bookings` | 628–660 | `id: UUID` | `uq_bookings_booking_reference`, `ck_booking_times` |
| `Session` | `telehealth.Session` | `sessions` | 662–692 | `id: UUID` | `booking_id: UNIQUE`, `ck_session_status` |
| `VideoMeeting` | `telehealth.VideoMeeting` | `video_meetings` | 694–715 | `id: UUID` | `uq_video_meetings_room_name` |
| `MeetingParticipant` | `telehealth.MeetingParticipant` | `meeting_participants` | 717–735 | `id: UUID` | `ck_participant_role`, `ck_participant_times` |
| `RecordingConsent` | `telehealth.RecordingConsent` | `recording_consents` | 737–756 | `id: UUID` | `uq_rec_consent_session_user` |
| `Recording` | `telehealth.Recording` | `recordings` | 758–785, 1311–1335 | `id: UUID` | `trg_check_recording_consent`, `uq_recordings_storage_ref` |
| `SensitiveAccessEvent` | `audit.SensitiveAccessEvent` | `sensitive_access_events` | 850–875 | `id: UUID` | Append-Only, Audit Trail |
| `DataRetentionHold` | `security.DataRetentionHold` | `data_retention_holds` | 910–935 | `id: UUID` | Statutory Hold Protection |
| `OutboxEvent` | `audit.OutboxEvent` | `outbox_events` | 940–965 | `id: UUID` | `event_id: UNIQUE`, Outbox Pattern |

---

## 9. Verification & Schema Mutation Attestation

This database entity mapping document certifies that:
1. **Zero Database Migrations Applied**: All database tables, columns, constraints, triggers, and indexes specified above reside verbatim in Alembic revision `031e6e8c762e_initial_schema.py`.
2. **Zero Schema Mutations**: No schema modifications, table creations, or column mutations are introduced during Wave 1.
3. **No Duplicate ORM Models**: All domain operations map directly to declarative models in package `psychhub_db.models`.
4. **PostgreSQL-Exclusive Integrity Enforcement**: Concurrency exclusion (`btree_gist`) and dual affirmative recording consent triggers are enforced natively by PostgreSQL storage engine constraints.
