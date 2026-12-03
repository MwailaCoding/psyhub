# Comprehensive Analysis: Phase 5 Database Models, PostgreSQL Constraints, Concurrency Controls, and RLS Architecture

**Document ID:** `PSYCHHUB-SURVEY-P5-DB-EXCLUSION-01`  
**Explorer:** Explorer D-Survey-1 (Phase 5 DB & Exclusion Constraint Explorer)  
**Date:** 2026-11-10  
**Target Focus:** Group D Domains (Therapist-Client Relationships, Intake, Consent, Availability, Booking, Live Sessions, Jitsi, Recording, and Payment Decoupling)  
**Primary Working Directory:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_survey_d1`  
**Migration Baseline:** `database/alembic/versions/031e6e8c762e_initial_schema.py` (Revision: `031e6e8c762e`, Created: `2026-11-10 12:38:14.608856+00:00`)  
**Core Models Package:** `database/src/psychhub_db/models`  
**Security & RLS Baseline:** `database/src/psychhub_db/security/apply_rls.py`  
**Connection & Session Baseline:** `database/src/psychhub_db/core/session.py` & `database/src/psychhub_db/core/engine.py`  

---

## Executive Summary

This report delivers a complete empirical investigation of the Phase 5 database architecture for the PsychHub backend platform. The investigation surveyed all SQLAlchemy 2.x declarative models, Alembic migrations, database scripts, concurrency tests, and Row-Level Security (RLS) definitions in the repository.

### Key Discoveries:
1. **The Double-Booking Exclusion Constraint**: Defined on table `slot_reservations` as `ex_slot_reservations_no_overlap` using the PostgreSQL `btree_gist` extension and `tstzrange` over `(start_time, end_time) WITH &&` conditioned on `professional_profile_id WITH =`, partially indexed via `WHERE (status IN ('reserved', 'confirmed'))`. On collision, PostgreSQL raises SQLState error code `23P01` (`exclusion_violation`), which maps to `SlotUnavailableConflictException` (`HTTP 409 Conflict`).
2. **Availability & Scheduling Modeling**: In Phase 5, there are **no separate physical tables** for `availability_rules`, `working_hours`, `time_slots`, `buffers`, or `overrides`. Instead, time reservation is handled entirely through dynamic intervals in `slot_reservations` against `professional_services` and `professional_profiles`. Scheduling logic, buffers, and working hour evaluations are computed at the service tier or dynamically evaluated against `SlotReservation` records.
3. **Unified Booking Architecture**: Direct booking and booking requests share a single table: `bookings`. Booking types are distinguished by column `booking_type: String(32)` (default `'direct_booking'`), and status transitions are recorded within `status: String(32)` (default `'confirmed'`). There are no separate tables for `appointments`, `booking_requests`, `reschedulings`, or `no_shows`.
4. **Decoupled Payment Boundary**: The payment domain (`payments`, `financial_obligations`, `payment_allocations`, `professional_earnings`) maintains strict structural separation from the booking and session domain. No foreign key directly references `bookings.id` or `sessions.id`. Instead, loose coupling is preserved via polymorphic target columns: `financial_obligations.target_type = 'session'` and `target_id = <session_id>`, and `professional_earnings.source_type = 'session'` and `source_id = <session_id>`.
5. **Live Sessions, Jitsi & Cloudflare R2 Recording**: The clinical session lifecycle is modeled in `sessions`, meeting infrastructure in `video_meetings` (default provider `'jitsi'`, room name unique), meeting participants in `meeting_participants`, recording consent in `recording_consents`, and private R2 video metadata in `recordings`. PostgreSQL BLOBs are strictly avoided; only Cloudflare R2 URIs (`storage_ref: String(512)`) and SHA256 checksums are stored. An automated database trigger (`trg_check_recording_consent`) strictly prevents inserting any recording without a prior `granted` recording consent record.
6. **Transaction Context & RLS**: All transactions flow through `transaction_context` in `psychhub_db.core.session`, which dynamically injects transaction-local PostgreSQL GUC parameters: `app.current_user_id`, `app.current_role`, and `app.current_tenant_id` via `set_config(..., is_local=true)`. Connection pooling in `psychhub_db.core.engine` enforces an aggressive pool checkin listener executing `RESET ALL; SELECT set_config(...)` to guarantee zero context leakage across connection checkouts.

---

## 1. PostgreSQL Exclusion Constraint Deep Dive

### 1.1 Exact DDL Definition
The double-booking prevention constraint was applied in Alembic migration `031e6e8c762e_initial_schema.py` (lines 1297–1309).

```sql
-- Step 1: Enable required extensions
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Step 2: Add GiST exclusion constraint on slot_reservations
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```

**Downgrade DDL** (lines 1422 in `031e6e8c762e_initial_schema.py`):
```sql
ALTER TABLE slot_reservations DROP CONSTRAINT IF EXISTS ex_slot_reservations_no_overlap;
```

### 1.2 Constraint Breakdown
| Component | Specification | Technical Rationale |
| :--- | :--- | :--- |
| **Target Table** | `slot_reservations` | Holds active reservation holds prior to and through booking confirmation. |
| **Constraint Name** | `ex_slot_reservations_no_overlap` | Explicit constraint identifier referenced across application error handlers and tests. |
| **Index Access Method** | `gist` (Generalized Search Tree) | Enables spatial and temporal range indexing. |
| **Prerequisite Extension** | `btree_gist` | Allows standard B-tree equality operator (`=`) on scalar `UUID` (`professional_profile_id`) to be combined with GiST range operators (`&&`). |
| **Column 1** | `professional_profile_id WITH =` | Partitions exclusion by therapist. Multiple professionals can hold identical time intervals concurrently without conflict. |
| **Column 2** | `tstzrange(start_time, end_time) WITH &&` | Converts start and end timestamps into a PostgreSQL timestamp with time zone range (`tstzrange`). The overlap operator `&&` returns true if any point in time is shared. |
| **Partial Index Filter** | `WHERE (status IN ('reserved', 'confirmed'))` | Restricts exclusion enforcement strictly to active reservation holds and confirmed bookings. |

### 1.3 Interval Semantics & Boundary Behavior
As implemented in `database/src/psychhub_db/core/types.py` (lines 126–146) and verified in `database/tests/concurrency/test_booking_slot_exclusion.py`:
1. **Half-Open Intervals `[)`**:
   - PostgreSQL `tstzrange(start_time, end_time)` defaults to `[start, end)` (inclusive start, exclusive end).
   - `make_booking_range(start, end)` constructs a half-open range `Range(lower=start, upper=end, bounds="[)")`.
2. **Back-to-Back Adjacency**:
   - Because intervals are half-open, adjacent slots sharing an exact boundary — e.g. Slot A: `[10:00, 11:00)` and Slot B: `[11:00, 12:00)` — **do not overlap**. Both insertions succeed without conflict.
3. **Releasing Slots via Status Transitions**:
   - Because the exclusion constraint has a partial predicate `WHERE (status IN ('reserved', 'confirmed'))`, updating a reservation to `status = 'released'` or `status = 'expired'` immediately removes the row from the partial index.
   - A subsequent client can reserve the identical time window immediately without requiring `DELETE` operations on `slot_reservations`.

### 1.4 SQLAlchemy Model Mapping
In `database/src/psychhub_db/models/bookings/__init__.py` (lines 29–46):
```python
class SlotReservation(Base):
    __tablename__ = "slot_reservations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    professional_profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("professional_profiles.id"), nullable=False)
    client_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    service_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("professional_services.id"), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="reserved", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_slot_res_duration"),
        CheckConstraint("status IN ('reserved', 'confirmed', 'released', 'expired')", name="ck_slot_res_status"),
    )
```
*Note*: The exclusion constraint is declared at the Alembic migration level via `op.execute(...)` rather than in SQLAlchemy's declarative `__table_args__` to avoid cross-dialect incompatibility when tests run under SQLite, while guaranteeing native PostgreSQL enforcement in staging and production.

### 1.5 Concurrency Exception Handling & Error Translation
When a race condition occurs (two concurrent requests attempt to reserve overlapping windows for the same professional):
1. **PostgreSQL Engine Level**: Aborts the second transaction with error code `23P01` (`exclusion_violation`).
2. **SQLAlchemy ORM Level**: Re-raises as `sqlalchemy.exc.IntegrityError` wrapping `psycopg.errors.ExclusionViolation: 23P01`.
3. **Application Layer Protocol**:
   - The router/service catches `IntegrityError`.
   - Checks if `"ex_slot_reservations_no_overlap"` or `"23p01"` is in `str(exc)`.
   - Maps the error to `SlotUnavailableConflictException`.
   - Returns HTTP `409 Conflict` with a structured payload suggesting alternative available slots.

---

## 2. Related Domain Entity Catalogue & Schema Mapping

The PsychHub database consists of 49 physical tables. The tables directly relevant to Group D (BE-WS07, BE-WS08, BE-WS09) span five core model packages:
1. `psychhub_db.models.identity` (Domain 1)
2. `psychhub_db.models.professionals` (Domain 2)
3. `psychhub_db.models.engagements` (Domain 4)
4. `psychhub_db.models.bookings` (Domain 4 cont.)
5. `psychhub_db.models.payments` & `finance` (Domain 5 — boundary decoupling)

---

### 2.1 Identity & Access Domain (`psychhub_db.models.identity`)

#### 1. `users` (Model: `User`)
- **Table Name:** `users`
- **Primary Key:** `id: UUID` (UUID v4)
- **Columns:**
  - `id`: `UUID` (PK, Not Null)
  - `email`: `String(255)` (Unique, Indexed, Not Null)
  - `password_hash`: `String(255)` (Not Null)
  - `account_status`: `String(32)` (Not Null, Default `'pending_verification'`)
  - `email_verified`: `Boolean` (Not Null, Default `False`)
  - `phone_number`: `String(32)` (Nullable)
  - `phone_verified`: `Boolean` (Not Null, Default `False`)
  - `failed_login_attempts`: `Integer` (Not Null, Default `0`)
  - `locked_until`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `updated_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
- **Constraints & Indexes:**
  - Check: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')` (`ck_user_status`)
  - Unique Index: `ix_users_lower_email` on `lower(email)`

#### 2. `user_profiles` (Model: `UserProfile`)
- **Table Name:** `user_profiles`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `user_id` $\rightarrow$ `users.id` (ON DELETE CASCADE, Unique)
- **Columns:**
  - `id`: `UUID` (PK)
  - `user_id`: `UUID` (FK, Unique, Not Null)
  - `first_name`: `String(100)` (Not Null)
  - `last_name`: `String(100)` (Not Null)
  - `display_name`: `String(100)` (Nullable)
  - `date_of_birth`: `Date` (Nullable)
  - `age_bracket`: `String(16)` (Nullable)
  - `timezone`: `String(64)` (Not Null, Default `'Africa/Nairobi'`)
  - `locale`: `String(10)` (Not Null, Default `'en'`)
  - `bio`: `Text` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`

#### 3. `roles` & `user_roles` (Models: `Role`, `UserRole`)
- **Table Name:** `roles`
  - `id`: `UUID` (PK)
  - `name`: `String(64)` (Unique, Not Null) — e.g. `'client'`, `'professional'`, `'compliance_officer'`, `'safeguarding_officer'`, `'super_admin'`
  - `description`: `Text` (Not Null)
  - `is_system_role`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)`
- **Table Name:** `user_roles`
  - `id`: `UUID` (PK)
  - `user_id`: `UUID` (FK $\rightarrow$ `users.id` ON DELETE CASCADE)
  - `role_id`: `UUID` (FK $\rightarrow$ `roles.id` ON DELETE CASCADE)
  - `assigned_at`: `DateTime(timezone=True)`
  - `assigned_by_user_id`: `UUID` (Nullable)
  - Unique Constraint: `uq_user_roles_user_role (user_id, role_id)`

#### 4. `auth_sessions` (Model: `AuthSession`)
- **Table Name:** `auth_sessions`
  - `id`: `UUID` (PK)
  - `user_id`: `UUID` (FK $\rightarrow$ `users.id` ON DELETE CASCADE)
  - `session_token_hash`: `String(255)` (Unique, Not Null)
  - `ip_address`: `String(45)` (Not Null)
  - `user_agent`: `Text` (Nullable)
  - `expires_at`: `DateTime(timezone=True)` (Not Null)
  - `is_revoked`: `Boolean` (Not Null, Default `False`)
  - `revoked_at`: `DateTime(timezone=True)` (Nullable)
  - `revocation_reason`: `String(128)` (Nullable)
  - `created_at`: `DateTime(timezone=True)`

---

### 2.2 Professionals Domain (`psychhub_db.models.professionals`)

#### 5. `professional_profiles` (Model: `ProfessionalProfile`)
- **Table Name:** `professional_profiles`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `user_id` $\rightarrow$ `users.id` (ON DELETE CASCADE, Unique)
- **Columns:**
  - `id`: `UUID` (PK)
  - `user_id`: `UUID` (FK, Unique, Not Null)
  - `professional_title`: `String(128)` (Not Null)
  - `headline`: `String(255)` (Nullable)
  - `bio`: `Text` (Not Null)
  - `consultation_duration_minutes`: `Integer` (Not Null, Default `60`)
  - `default_hourly_rate`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `is_published`: `Boolean` (Not Null, Default `False`)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`

#### 6. `professional_services` (Model: `ProfessionalService`)
- **Table Name:** `professional_services`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `professional_profile_id` $\rightarrow$ `professional_profiles.id` (ON DELETE CASCADE)
- **Columns:**
  - `id`: `UUID` (PK)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `title`: `String(255)` (Not Null)
  - `description`: `Text` (Not Null)
  - `service_type`: `String(32)` (Not Null) — e.g. `'individual_therapy'`, `'couples_therapy'`, `'clinical_assessment'`
  - `duration_minutes`: `Integer` (Not Null)
  - `price`: `Numeric(12, 2)` (Not Null)
  - `currency`: `String(3)` (Not Null, Default `'KES'`)
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`
- **Constraints:**
  - Check: `duration_minutes > 0` (`ck_pro_service_duration`)
  - Check: `price >= 0` (`ck_pro_service_price`)

#### 7. `professional_authorizations` (Model: `ProfessionalAuthorization`)
- **Table Name:** `professional_authorizations`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (ON DELETE CASCADE, Unique)
  - `authorized_by_user_id` $\rightarrow$ `users.id`
- **Columns:**
  - `id`: `UUID` (PK)
  - `professional_profile_id`: `UUID` (FK, Unique, Not Null)
  - `authorization_status`: `String(32)` (Not Null, Default `'pending'`)
  - `authorized_by_user_id`: `UUID` (FK, Not Null)
  - `authorized_at`: `DateTime(timezone=True)`
  - `expires_at`: `DateTime(timezone=True)` (Not Null)
  - `restrictions`: `Text` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`

#### 8. `credential_documents` (Model: `CredentialDocument`)
- **Table Name:** `credential_documents`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `credential_id` $\rightarrow$ `professional_credentials.id` (ON DELETE CASCADE)
- **Columns:**
  - `id`: `UUID` (PK)
  - `credential_id`: `UUID` (FK, Not Null)
  - `storage_ref`: `String(512)` (Not Null)
  - `file_name`: `String(255)` (Not Null)
  - `file_size_bytes`: `Integer` (Not Null)
  - `mime_type`: `String(100)` (Not Null)
  - `sha256_checksum`: `String(64)` (Not Null)
  - `uploaded_at`: `DateTime(timezone=True)`
- **Security Invariant:** Enforces `FORCE ROW LEVEL SECURITY`.

---

### 2.3 Engagements, Intake & Consent Domain (`psychhub_db.models.engagements`)

#### 9. `client_professional_relationships` (Model: `ClientProfessionalRelationship`)
- **Table Name:** `client_professional_relationships`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `client_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `client_user_id`: `UUID` (FK, Not Null)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `status`: `String(32)` (Not Null, Default `'active'`) — valid lifecycle states: `'active'`, `'paused'`, `'terminated'`
  - `established_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `terminated_at`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`

#### 10. `intake_forms` (Model: `IntakeForm`)
- **Table Name:** `intake_forms`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `professional_profile_id` $\rightarrow$ `professional_profiles.id` (Nullable — null represents platform standard default form)
- **Columns:**
  - `id`: `UUID` (PK)
  - `professional_profile_id`: `UUID` (FK, Nullable)
  - `title`: `String(255)` (Not Null)
  - `description`: `Text` (Nullable)
  - `version`: `Integer` (Not Null, Default `1`)
  - `is_active`: `Boolean` (Not Null, Default `True`)
  - `created_at`: `DateTime(timezone=True)`

#### 11. `intake_questions` (Model: `IntakeQuestion`)
- **Table Name:** `intake_questions`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `intake_form_id` $\rightarrow$ `intake_forms.id` (ON DELETE CASCADE)
- **Columns:**
  - `id`: `UUID` (PK)
  - `intake_form_id`: `UUID` (FK, Not Null)
  - `question_key`: `String(64)` (Not Null)
  - `question_text`: `Text` (Not Null)
  - `question_type`: `String(32)` (Not Null, Default `'text'`) — e.g. `'text'`, `'textarea'`, `'boolean'`, `'single_choice'`, `'multi_choice'`
  - `options`: `Text` (Nullable, JSON-serialized string default `'[]'`)
  - `is_required`: `Boolean` (Not Null, Default `True`)
  - `display_order`: `Integer` (Not Null)

#### 12. `intake_submissions` (Model: `IntakeSubmission`)
- **Table Name:** `intake_submissions`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `intake_form_id` $\rightarrow$ `intake_forms.id` (RESTRICT)
  - `client_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `relationship_id` $\rightarrow$ `client_professional_relationships.id` (Nullable)
  - `reviewed_by_user_id` $\rightarrow$ `users.id` (Nullable)
- **Columns:**
  - `id`: `UUID` (PK)
  - `intake_form_id`: `UUID` (FK, Not Null)
  - `client_user_id`: `UUID` (FK, Not Null)
  - `relationship_id`: `UUID` (FK, Nullable)
  - `submission_status`: `String(32)` (Not Null, Default `'submitted'`) — `'draft'`, `'submitted'`, `'reviewed'`
  - `submitted_at`: `DateTime(timezone=True)` (Not Null, Default `utcnow`)
  - `reviewed_at`: `DateTime(timezone=True)` (Nullable)
  - `reviewed_by_user_id`: `UUID` (FK, Nullable)

#### 13. `intake_responses` (Model: `IntakeResponse`)
- **Table Name:** `intake_responses`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `submission_id` $\rightarrow` `intake_submissions.id` (ON DELETE CASCADE)
  - `question_id` $\rightarrow` `intake_questions.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `submission_id`: `UUID` (FK, Not Null)
  - `question_id`: `UUID` (FK, Not Null)
  - `response_value`: `Text` (Not Null) — Clinical response payload
  - `created_at`: `DateTime(timezone=True)`
- **Constraints & Security:**
  - Unique: `uq_intake_resp_sub_q (submission_id, question_id)`
  - Security Invariant: Enforces `FORCE ROW LEVEL SECURITY`. Policy restricts access strictly to submitting client, assigned active professional, and super_admin.

#### 14. `consent_types`, `consent_versions`, & `consent_records`
- **Table Name:** `consent_types`
  - `id`: `UUID` (PK)
  - `code`: `String(64)` (Unique, Not Null) — e.g. `'service_participation'`, `'recording_consent'`, `'privacy_policy'`
  - `name`: `String(128)` (Not Null)
  - `description`: `Text` (Not Null)
  - `is_mandatory`: `Boolean` (Not Null, Default `True`)
- **Table Name:** `consent_versions`
  - `id`: `UUID` (PK)
  - `consent_type_id`: `UUID` (FK $\rightarrow$ `consent_types.id`)
  - `version_number`: `String(32)` (Not Null) — e.g. `'v1.0'`
  - `title`: `String(255)` (Not Null)
  - `content_text`: `Text` (Not Null)
  - `effective_from`: `DateTime(timezone=True)`
  - `effective_to`: `DateTime(timezone=True)` (Nullable)
  - `is_published`: `Boolean` (Not Null, Default `True`)
- **Table Name:** `consent_records`
  - `id`: `UUID` (PK)
  - `user_id`: `UUID` (FK $\rightarrow$ `users.id`)
  - `consent_version_id`: `UUID` (FK $\rightarrow$ `consent_versions.id`)
  - `status`: `String(32)` (Not Null, Default `'granted'`) — `'granted'`, `'declined'`, `'withdrawn'`
  - `granted_at`: `DateTime(timezone=True)`
  - `withdrawn_at`: `DateTime(timezone=True)` (Nullable)
  - `ip_address`: `String(45)` (Not Null)
  - `user_agent`: `Text` (Nullable)
  - Security Invariant: Enforces `FORCE ROW LEVEL SECURITY`.

---

### 2.4 Bookings, Sessions & Video Conferencing Domain (`psychhub_db.models.bookings`)

#### 15. `slot_reservations` (Model: `SlotReservation`)
- **Table Name:** `slot_reservations`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
  - `client_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `service_id` $\rightarrow$ `professional_services.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `client_user_id`: `UUID` (FK, Not Null)
  - `service_id`: `UUID` (FK, Not Null)
  - `start_time`: `DateTime(timezone=True)` (Not Null)
  - `end_time`: `DateTime(timezone=True)` (Not Null)
  - `status`: `String(32)` (Not Null, Default `'reserved'`)
  - `expires_at`: `DateTime(timezone=True)` (Not Null) — TTL expiration timestamp (default 15 minutes)
  - `created_at`: `DateTime(timezone=True)`
- **Constraints & Indexes:**
  - Check: `end_time > start_time` (`ck_slot_res_duration`)
  - Check: `status IN ('reserved', 'confirmed', 'released', 'expired')` (`ck_slot_res_status`)
  - **Exclusion Constraint:** `ex_slot_reservations_no_overlap` (`EXCLUDE USING gist (professional_profile_id WITH =, tstzrange(start_time, end_time) WITH &&) WHERE (status IN ('reserved', 'confirmed'))`)

#### 16. `bookings` (Model: `Booking`)
- **Table Name:** `bookings`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `client_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `professional_profile_id` $\rightarrow$ `professional_profiles.id` (RESTRICT)
  - `service_id` $\rightarrow$ `professional_services.id` (RESTRICT)
  - `slot_reservation_id` $\rightarrow$ `slot_reservations.id` (Nullable, Unique)
- **Columns:**
  - `id`: `UUID` (PK)
  - `booking_reference`: `String(32)` (Unique, Not Null) — e.g. `'BK-XXXXX'`
  - `client_user_id`: `UUID` (FK, Not Null)
  - `professional_profile_id`: `UUID` (FK, Not Null)
  - `service_id`: `UUID` (FK, Not Null)
  - `slot_reservation_id`: `UUID` (FK, Unique, Nullable)
  - `start_time`: `DateTime(timezone=True)` (Not Null)
  - `end_time`: `DateTime(timezone=True)` (Not Null)
  - `price_snapshot`: `Numeric(12, 2)` (Not Null) — Immutable price locked at time of booking
  - `currency_snapshot`: `String(3)` (Not Null, Default `'KES'`)
  - `booking_type`: `String(32)` (Not Null, Default `'direct_booking'`) — `'direct_booking'`, `'booking_request'`
  - `status`: `String(32)` (Not Null, Default `'confirmed'`) — `'confirmed'`, `'pending_acceptance'`, `'cancelled'`, `'rescheduled'`, `'no_show'`, `'completed'`
  - `cancellation_reason`: `Text` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`
- **Constraints:**
  - Unique: `uq_bookings_booking_reference (booking_reference)`
  - Unique: `uq_bookings_slot_reservation_id (slot_reservation_id)`

#### 17. `sessions` (Model: `SessionModel`)
- **Table Name:** `sessions`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `booking_id` $\rightarrow$ `bookings.id` (Unique, RESTRICT)
  - `professional_user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `client_user_id` $\rightarrow$ `users.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `booking_id`: `UUID` (FK, Unique, Not Null)
  - `professional_user_id`: `UUID` (FK, Not Null)
  - `client_user_id`: `UUID` (FK, Not Null)
  - `session_status`: `String(32)` (Not Null, Default `'scheduled'`) — `'scheduled'`, `'started'`, `'completed'`, `'cancelled'`, `'no_show'`
  - `actual_start`: `DateTime(timezone=True)` (Nullable)
  - `actual_end`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
  - `updated_at`: `DateTime(timezone=True)`
- **Constraints:**
  - Unique: `uq_sessions_booking_id (booking_id)`

#### 18. `video_meetings` (Model: `VideoMeeting`)
- **Table Name:** `video_meetings`
- **Primary Key:** `id: UUID`
- **Foreign Keys:** `session_id` $\rightarrow$ `sessions.id` (ON DELETE CASCADE)
- **Columns:**
  - `id`: `UUID` (PK)
  - `session_id`: `UUID` (FK, Not Null)
  - `room_name`: `String(255)` (Unique, Not Null) — e.g. `'psychhub-room-UUID'`
  - `meeting_provider`: `String(32)` (Not Null, Default `'jitsi'`)
  - `meeting_status`: `String(32)` (Not Null, Default `'created'`) — `'created'`, `'in_progress'`, `'ended'`, `'failed'`
  - `started_at`: `DateTime(timezone=True)` (Nullable)
  - `ended_at`: `DateTime(timezone=True)` (Nullable)
  - `created_at`: `DateTime(timezone=True)`
- **Constraints:**
  - Unique: `uq_video_meetings_room_name (room_name)`

#### 19. `meeting_participants` (Model: `MeetingParticipant`)
- **Table Name:** `meeting_participants`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `video_meeting_id` $\rightarrow$ `video_meetings.id` (ON DELETE CASCADE)
  - `user_id` $\rightarrow$ `users.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `video_meeting_id`: `UUID` (FK, Not Null)
  - `user_id`: `UUID` (FK, Not Null)
  - `participant_role`: `String(32)` (Not Null, Default `'participant'`) — `'host'`, `'participant'`
  - `joined_at`: `DateTime(timezone=True)`
  - `left_at`: `DateTime(timezone=True)` (Nullable)

#### 20. `recording_consents` (Model: `RecordingConsent`)
- **Table Name:** `recording_consents`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `session_id` $\rightarrow$ `sessions.id` (ON DELETE CASCADE)
  - `video_meeting_id` $\rightarrow$ `video_meetings.id` (Nullable)
  - `user_id` $\rightarrow$ `users.id` (RESTRICT)
  - `consent_record_id` $\rightarrow$ `consent_records.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `session_id`: `UUID` (FK, Not Null)
  - `video_meeting_id`: `UUID` (FK, Nullable)
  - `user_id`: `UUID` (FK, Not Null)
  - `consent_record_id`: `UUID` (FK, Not Null)
  - `decision`: `String(16)` (Not Null, Default `'granted'`) — `'granted'`, `'denied'`
  - `captured_at`: `DateTime(timezone=True)`
- **Constraints:**
  - Unique: `uq_rec_consent_session_user (session_id, user_id)`

#### 21. `recordings` (Model: `RecordingMetadata`)
- **Table Name:** `recordings`
- **Primary Key:** `id: UUID`
- **Foreign Keys:**
  - `session_id` $\rightarrow$ `sessions.id` (ON DELETE CASCADE)
  - `recording_consent_id` $\rightarrow$ `recording_consents.id` (RESTRICT)
- **Columns:**
  - `id`: `UUID` (PK)
  - `session_id`: `UUID` (FK, Not Null)
  - `recording_consent_id`: `UUID` (FK, Not Null)
  - `storage_ref`: `String(512)` (Not Null) — e.g. `'r2://psychhub-recordings/{session_id}/recording.mp4'`
  - `file_size_bytes`: `Integer` (Not Null)
  - `duration_seconds`: `Integer` (Not Null)
  - `mime_type`: `String(100)` (Not Null, Default `'video/mp4'`)
  - `sha256_checksum`: `String(64)` (Not Null)
  - `recording_status`: `String(32)` (Not Null, Default `'stored'`) — `'processing'`, `'stored'`, `'failed'`, `'purged'`
  - `created_at`: `DateTime(timezone=True)`
- **Database Trigger Invariant:**
  - `trg_check_recording_consent` executes function `check_recording_consent_before_insert()`.
  - Verifies that `recording_consents` has `decision = 'granted'` for `NEW.recording_consent_id`.
  - If not found or denied, raises `EXCEPTION 'Cannot create recording %: Valid granted recording consent % required'`.

---

### 2.5 Payments & Boundary Separation (`psychhub_db.models.payments` & `finance`)

#### Boundary Separation Analysis:
The payment architecture explicitly separates financial tracking from clinical bookings and sessions.
- **No Direct Foreign Key to `bookings` or `sessions`**:
  - `financial_obligations`: Uses polymorphic columns `target_type: String(32)` (e.g. `'session'`) and `target_id: UUID` (referencing `sessions.id`).
  - `payments`: Uses `payment_purpose: String(32)` (`'session_payment'`, `'programme_purchase'`, etc.).
  - `professional_earnings`: Uses `source_type: String(32)` (e.g. `'session'`) and `source_id: UUID` (referencing `sessions.id`).
- **Absence of Invoices Table**: Invoicing in PsychHub is synthesized dynamically from `financial_obligations` and `payment_allocations`. There is no physical `invoices` table in PostgreSQL.

---

## 3. Transaction Boundaries, Concurrency Controls & Security Architecture

### 3.1 Session Lifecycle & Transaction Scoping (`session.py`)
Transaction management is encapsulated in `psychhub_db.core.session`:
1. **Engine Configuration**:
   - `autoflush=False`: Prohibits premature flushes prior to explicit business validation.
   - `expire_on_commit=False`: Retains entity attributes in memory after commit for FastAPI response serialization without extra queries.
2. **`transaction_context`**:
   - Manages nested transactions:
     ```python
     is_nested = current_session.in_transaction()
     if is_nested:
         trans_ctx = current_session.begin_nested()  # SAVEPOINT
     else:
         trans_ctx = current_session.begin()         # ROOT TRANSACTION
     ```
   - Injects PostgreSQL transaction-local GUCs:
     ```sql
     SELECT set_config('app.current_user_id', :user_id, true),
            set_config('app.current_role', :role, true),
            set_config('app.current_tenant_id', :tenant_id, true);
     ```
     Parameter 3 (`is_local=true`) mandates transaction scope. The variables automatically revert upon `COMMIT` or `ROLLBACK`.
   - Read-only enforcement:
     ```sql
     SET TRANSACTION READ ONLY;
     ```
     In read-only mode, forces rollback on exit to ensure zero database state mutation.

### 3.2 Connection Pool Lifecycle & Context Sanitization (`engine.py`)
To prevent connection pool poisoning and session variable leakage across pooled connections:
1. **`on_connect`**:
   ```sql
   SET timezone = 'UTC';
   SET client_encoding = 'UTF8';
   ```
2. **`on_checkin`**:
   ```sql
   RESET ALL;
   SELECT set_config('app.current_user_id', '', false),
          set_config('app.current_role', '', false),
          set_config('app.current_tenant_id', '', false);
   ```
   If connection state clearing raises any exception, the hook calls `connection_record.invalidate()`, purging the physical socket connection from `QueuePool`.

### 3.3 Concurrency Controls Summary Matrix
| Concurrency Vector | Mechanism | Error / Behavior | Application Resolution |
| :--- | :--- | :--- | :--- |
| **Double-Booking / Overlapping Slots** | `btree_gist` Exclusion Constraint (`ex_slot_reservations_no_overlap`) | Error `23P01` (`exclusion_violation`) | Catch `IntegrityError` $\rightarrow$ Return `HTTP 409 Conflict` with slot suggestions. |
| **Simultaneous Slot Hold (Race Condition)** | Exclusion constraint on `slot_reservations` + 15 min TTL | First transaction commits hold; second transaction aborts | Second client notified slot was taken; offered immediate alternatives. |
| **Webhook Duplicate Delivery** | Unique index on `provider_events(idempotency_key)` | Error `23505` (`unique_violation`) | Catch `IntegrityError` $\rightarrow$ Return cached success without re-executing ledger. |
| **Double-Entry Ledger Imbalance** | Trigger `trg_ledger_transaction_balance` | Exception: debits $\ne$ credits | Transaction aborted before posting. |
| **Posted Ledger Mutation** | Trigger `trg_ledger_entry_immutable` | Exception: cannot edit posted entry | Immutable; modifications rejected. |
| **Unauthorized Video Recording** | Trigger `trg_check_recording_consent` | Exception: valid consent missing | Insert blocked; recording cannot proceed without consent. |

### 3.4 Row-Level Security (RLS) Policies (`apply_rls.py`)
Five tables strictly enforce `FORCE ROW LEVEL SECURITY`:
1. `safeguarding_cases` & `safeguarding_evidence`: Accessible only to assigned `safeguarding_officer` or `super_admin`.
2. `intake_responses`:
   ```sql
   CREATE POLICY p_intake_responses_access ON intake_responses
       AS RESTRICTIVE FOR ALL
       USING (
           current_setting('app.current_role', true) = 'super_admin'
           OR EXISTS (
               SELECT 1 FROM intake_submissions sub
               WHERE sub.id = intake_responses.submission_id
                 AND (
                     sub.client_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                     OR EXISTS (
                         SELECT 1 FROM client_professional_relationships rel
                         JOIN professional_profiles pp ON pp.id = rel.professional_profile_id
                         WHERE rel.id = sub.relationship_id
                           AND pp.user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                           AND rel.status = 'active'
                     )
                 )
           )
       );
   ```
3. `consent_records`: Accessible only to the owning user, `compliance_officer`, or `super_admin`.
4. `credential_documents`: Accessible only to the owning professional, `compliance_officer`, or `super_admin`.

---

## 4. Phase 5 Schema Gap Analysis for Group D Specifications

During this investigation, particular attention was paid to Group D's requirements (BE-WS07, BE-WS08, BE-WS09) to identify which concepts are supported directly by Phase 5 tables versus which concepts must be modeled logically in Phase 6 without modifying the database schema:

| Group D Requirement | Phase 5 Physical Table | Status / Architectural Guidance |
| :--- | :--- | :--- |
| **Therapist-Client Relationship Lifecycle** | `client_professional_relationships` | **Fully Supported**: Has `status` (`'active'`, `'paused'`, `'terminated'`), `established_at`, `terminated_at`. |
| **Intake Questionnaire & Versioning** | `intake_forms`, `intake_questions` | **Fully Supported**: Form versioning via `version: Integer`, question types, display orders. |
| **Intake Submissions & Clinical Responses** | `intake_submissions`, `intake_responses` | **Fully Supported**: Submissions link to relationships; responses protected by `FORCE ROW LEVEL SECURITY`. |
| **Versioned Consent** | `consent_types`, `consent_versions`, `consent_records` | **Fully Supported**: Immutable consent capture with IP address and timestamp. |
| **Pre-Recording Consent** | `recording_consents` | **Fully Supported**: Distinct `decision` (`'granted'`, `'denied'`) enforced by DB trigger. |
| **Working Hours / Availability Rules** | *No separate table* | **Logical / Application-Layer**: Phase 5 does not contain `working_hours` or `availability_rules` tables. Working hours and rules must be evaluated in service logic or stored as JSON attributes, with reserved windows committed to `slot_reservations`. |
| **Buffer Times & Schedule Overrides** | *No separate table* | **Logical / Application-Layer**: Buffer intervals between appointments must be factored into `end_time` calculations or verified in the booking service against `slot_reservations`. |
| **Direct Booking vs Booking Requests** | `bookings` | **Fully Supported**: Unified in `bookings` using `booking_type = 'direct_booking'` vs `'booking_request'`, and `status`. |
| **Double-Booking Prevention** | `slot_reservations` (`ex_slot_reservations_no_overlap`) | **Fully Supported**: Native PostgreSQL `btree_gist` exclusion constraint. |
| **Rescheduling / Cancellations / No-Shows** | `bookings` | **Fully Supported**: Handled via `bookings.status` (`'rescheduled'`, `'cancelled'`, `'no_show'`) and `bookings.cancellation_reason`. |
| **Live Jitsi Video Meetings** | `video_meetings`, `meeting_participants` | **Fully Supported**: Unique room names, provider tracking (`'jitsi'`), participant join/leave timestamps. |
| **Cloudflare R2 Recording Storage** | `recordings` | **Fully Supported**: Stores R2 URIs (`storage_ref`), sha256 checksums, byte counts; zero video binaries in PostgreSQL. |
| **Payment & Financial Decoupling** | `financial_obligations`, `professional_earnings` | **Fully Supported**: Decoupled via polymorphic target references; no hard foreign keys to bookings or sessions. |
| **Detailed Psychotherapy EHR Notes** | *Intentionally Omitted* | **Out of MVP Scope**: Strict compliance with Wave 1 constraint — detailed EHR / clinical notes tables are intentionally excluded. |

---

## 5. Summary Table: Complete Entity Mapping Reference for Group D

| Entity / Model | Physical Table Name | Primary Key | Critical Foreign Keys | Unique / Exclusion Constraints | Check Constraints | RLS Enforcement |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `User` | `users` | `id (UUID)` | None | `lower(email)` | `account_status IN (...)` | No |
| `UserProfile` | `user_profiles` | `id (UUID)` | `user_id -> users.id` | `user_id` | None | No |
| `ProfessionalProfile` | `professional_profiles` | `id (UUID)` | `user_id -> users.id` | `user_id` | None | No |
| `ProfessionalService` | `professional_services` | `id (UUID)` | `professional_profile_id -> professional_profiles.id` | None | `duration_minutes > 0`, `price >= 0` | No |
| `ClientProfessionalRelationship` | `client_professional_relationships` | `id (UUID)` | `client_user_id -> users.id`, `professional_profile_id -> professional_profiles.id` | None | None | No |
| `IntakeForm` | `intake_forms` | `id (UUID)` | `professional_profile_id -> professional_profiles.id` | None | None | No |
| `IntakeQuestion` | `intake_questions` | `id (UUID)` | `intake_form_id -> intake_forms.id` | None | None | No |
| `IntakeSubmission` | `intake_submissions` | `id (UUID)` | `intake_form_id`, `client_user_id`, `relationship_id` | None | None | No |
| `IntakeResponse` | `intake_responses` | `id (UUID)` | `submission_id`, `question_id` | `(submission_id, question_id)` | None | **YES (`FORCE RLS`)** |
| `ConsentRecord` | `consent_records` | `id (UUID)` | `user_id`, `consent_version_id` | None | None | **YES (`FORCE RLS`)** |
| `SlotReservation` | `slot_reservations` | `id (UUID)` | `professional_profile_id`, `client_user_id`, `service_id` | **`ex_slot_reservations_no_overlap` (GiST Exclusion)** | `end_time > start_time`, `status IN (...)` | No |
| `Booking` | `bookings` | `id (UUID)` | `client_user_id`, `professional_profile_id`, `service_id`, `slot_reservation_id` | `booking_reference`, `slot_reservation_id` | None | No |
| `SessionModel` | `sessions` | `id (UUID)` | `booking_id`, `professional_user_id`, `client_user_id` | `booking_id` | None | No |
| `VideoMeeting` | `video_meetings` | `id (UUID)` | `session_id -> sessions.id` | `room_name` | None | No |
| `MeetingParticipant` | `meeting_participants` | `id (UUID)` | `video_meeting_id`, `user_id` | None | None | No |
| `RecordingConsent` | `recording_consents` | `id (UUID)` | `session_id`, `video_meeting_id`, `user_id`, `consent_record_id` | `(session_id, user_id)` | None | No |
| `RecordingMetadata` | `recordings` | `id (UUID)` | `session_id`, `recording_consent_id` | None | None (Trigger: `trg_check_recording_consent`) | No |
| `FinancialObligation` | `financial_obligations` | `id (UUID)` | `debtor_user_id -> users.id` | None (Polymorphic `target_type`, `target_id`) | `amount_due > 0`, `status IN (...)` | No |
| `ProfessionalEarning` | `professional_earnings` | `id (UUID)` | `professional_profile_id`, `allocation_id` | `allocation_id` (Polymorphic `source_type`, `source_id`) | `gross_amount > 0`, `net_earning = gross - comm - fee` | No |
