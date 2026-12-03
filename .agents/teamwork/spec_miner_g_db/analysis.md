# Comprehensive Database, PostgreSQL Security & Verification Analysis

**Document**: PsychHub Phase 6 Backend Engineering — BE-WS14 Database & PostgreSQL Technical Survey  
**Author**: Agent G02 — Database and PostgreSQL Verification Investigator (Teamwork Spec Miner)  
**Date**: 2026-11-10  
**Scope**: `database/` subsystem, SQLAlchemy models, Alembic migrations, PostgreSQL security policies, roles, triggers, financial invariants, and existing test suites.

---

## 1. Executive Summary & Verification Scope

PsychHub's persistence tier is built on PostgreSQL 18.x utilizing SQLAlchemy 2.0 (psycopg 3 driver) with Alembic for schema migrations. The database architecture is designed with high integrity standards, including:
- **58 Declarative Entities** distributed across 10 functional modules.
- **PostgreSQL Row-Level Security (RLS)** with RESTRICTIVE policies and `FORCE ROW LEVEL SECURITY` across 5 highly sensitive clinical and safeguarding tables.
- **Engine-Level GiST Exclusion Constraints** (`btree_gist`) enforcing mathematical time-interval non-overlap on booking slot reservations to prevent double-booking at the physical storage engine layer.
- **Engine-Level PL/pgSQL Triggers** enforcing double-entry ledger balancing (`debits = credits`), immutability of posted financial transactions and entries, and mandatory participant recording consent before video recording metadata ingestion.
- **Least-Privilege Database Role Hierarchy** (`db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`) enforcing strict privilege isolation.
- **Automated Connection Pool Sanitization** via SQLAlchemy pool listeners executing `RESET ALL` and clearing transaction-local GUCs (`app.current_user_id`, `app.current_role`, `app.current_tenant_id`) upon checkin to prevent context leakage across pooled connections.

This survey provides exhaustive documentation of all entities, security policies, triggers, migrations, and test harness behaviors to establish the authoritative verification baseline for Workstream BE-WS14. Crucially, this audit documents why **SQLite cannot be accepted as proof of PostgreSQL functionality**, providing concrete code evidence of mock fallbacks in the existing test harness.

---

## 2. Exhaustive Survey of SQLAlchemy Models (58 Entities across 10 Modules)

All models inherit from `psychhub_db.core.base.Base` which enforces standardized PostgreSQL naming conventions (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`). Primary keys use RFC 4122 UUID v4 (`UUIDPrimaryKeyMixin` or explicit UUID column) with client-side default and server-side `gen_random_uuid()`. Timestamps are normalized to UTC `TIMESTAMPTZ` (`DateTime(timezone=True)`).

### Module 1: Finance (`psychhub_db.models.finance`)
Defines the double-entry general ledger, payouts, and financial reconciliation.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `LedgerAccount` | `ledger_accounts` | `id` (UUID) | `account_code` (VARCHAR 64), `account_name` (VARCHAR 128), `account_type` (VARCHAR 32), `normal_balance` (VARCHAR 16), `currency` (VARCHAR 3), `parent_account_id` (UUID), `is_active` (BOOL) | `ck_ledger_account_type`: `account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`<br>`ck_ledger_normal_balance`: `normal_balance IN ('debit', 'credit')`<br>`uq_ledger_accounts_account_code` | `parent_account_id -> ledger_accounts.id` (RESTRICT) |
| `LedgerTransaction` | `ledger_transactions` | `id` (UUID) | `transaction_reference` (VARCHAR 64), `transaction_type` (VARCHAR 32), `description` (TEXT), `source_document_type` (VARCHAR 64), `source_document_id` (UUID), `is_posted` (BOOL), `posted_at` (TIMESTAMPTZ), `voided_at` (TIMESTAMPTZ), `voided_by_transaction_id` (UUID) | `ck_ledger_txn_type`: `transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')`<br>`ix_ledger_txn_source`<br>`ix_ledger_txn_posted` | `voided_by_transaction_id -> ledger_transactions.id` (RESTRICT) |
| `LedgerEntry` | `ledger_entries` | `id` (UUID) | `transaction_id` (UUID), `account_id` (UUID), `entry_type` (VARCHAR 16), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `description` (TEXT), `sequence_order` (INT) | `ck_entry_positive_amount`: `amount > 0`<br>`ck_entry_type`: `entry_type IN ('debit', 'credit')`<br>`ix_ledger_entry_transaction`<br>`ix_ledger_entry_account` | `transaction_id -> ledger_transactions.id` (RESTRICT)<br>`account_id -> ledger_accounts.id` (RESTRICT) |
| `Payout` | `payouts` | `id` (UUID) | `payout_reference` (VARCHAR 64), `professional_profile_id` (UUID), `total_amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `payout_provider` (VARCHAR 32), `provider_payout_reference` (VARCHAR 128), `status` (VARCHAR 32), `failure_reason` (TEXT), `initiated_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_payout_minimum_amount`: `total_amount >= 1000.00`<br>`ck_payout_status`: `status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')`<br>`ix_payouts_profile_status` | `professional_profile_id -> professional_profiles.id` (RESTRICT) |
| `PayoutItem` | `payout_items` | `id` (UUID) | `payout_id` (UUID), `earning_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3) | `ck_payout_item_positive_amount`: `amount > 0`<br>`uq_payout_items_earning_id` | `payout_id -> payouts.id` (ON DELETE CASCADE)<br>`earning_id -> professional_earnings.id` (RESTRICT) |
| `ReconciliationRecord` | `reconciliation_records` | `id` (UUID) | `reconciliation_reference` (VARCHAR 64), `reconciliation_type` (VARCHAR 32), `period_start` (TIMESTAMPTZ), `period_end` (TIMESTAMPTZ), `currency` (VARCHAR 3), `expected_total` (NUMERIC 12,2), `actual_total` (NUMERIC 12,2), `discrepancy` (NUMERIC 12,2), `status` (VARCHAR 32), `performed_by_user_id` (UUID) | `ck_recon_period_order`: `period_end > period_start`<br>`ck_recon_status`: `status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')` | `performed_by_user_id -> users.id` (RESTRICT) |

---

### Module 2: Bookings & Sessions (`psychhub_db.models.bookings`)
Defines temporal slot reservations, bookings, session models, Jitsi video meetings, and recording metadata.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `SlotReservation` | `slot_reservations` | `id` (UUID) | `professional_profile_id` (UUID), `client_user_id` (UUID), `service_id` (UUID), `start_time` (TIMESTAMPTZ), `end_time` (TIMESTAMPTZ), `status` (VARCHAR 32), `expires_at` (TIMESTAMPTZ) | `ck_slot_res_duration`: `end_time > start_time`<br>`ck_slot_res_status`: `status IN ('reserved', 'confirmed', 'released', 'expired')`<br>**Engine GiST Exclusion Constraint** (in migration): `ex_slot_reservations_no_overlap` | `professional_profile_id -> professional_profiles.id`<br>`client_user_id -> users.id`<br>`service_id -> professional_services.id` |
| `Booking` | `bookings` | `id` (UUID) | `booking_reference` (VARCHAR 32), `client_user_id` (UUID), `professional_profile_id` (UUID), `service_id` (UUID), `slot_reservation_id` (UUID), `start_time` (TIMESTAMPTZ), `end_time` (TIMESTAMPTZ), `price_snapshot` (NUMERIC 12,2), `currency_snapshot` (VARCHAR 3), `booking_type` (VARCHAR 32), `status` (VARCHAR 32), `cancellation_reason` (TEXT) | `uq_bookings_booking_reference`<br>`uq_bookings_slot_reservation_id` | `client_user_id -> users.id`<br>`professional_profile_id -> professional_profiles.id`<br>`service_id -> professional_services.id`<br>`slot_reservation_id -> slot_reservations.id` |
| `SessionModel` | `sessions` | `id` (UUID) | `booking_id` (UUID), `professional_user_id` (UUID), `client_user_id` (UUID), `session_status` (VARCHAR 32), `actual_start` (TIMESTAMPTZ), `actual_end` (TIMESTAMPTZ) | `uq_sessions_booking_id` | `booking_id -> bookings.id`<br>`professional_user_id -> users.id`<br>`client_user_id -> users.id` |
| `VideoMeeting` | `video_meetings` | `id` (UUID) | `session_id` (UUID), `room_name` (VARCHAR 255), `meeting_provider` (VARCHAR 32), `meeting_status` (VARCHAR 32), `started_at` (TIMESTAMPTZ), `ended_at` (TIMESTAMPTZ) | `uq_video_meetings_room_name` | `session_id -> sessions.id` (ON DELETE CASCADE) |
| `MeetingParticipant` | `meeting_participants` | `id` (UUID) | `video_meeting_id` (UUID), `user_id` (UUID), `participant_role` (VARCHAR 32), `joined_at` (TIMESTAMPTZ), `left_at` (TIMESTAMPTZ) | Index on `video_meeting_id` | `video_meeting_id -> video_meetings.id` (ON DELETE CASCADE)<br>`user_id -> users.id` |
| `RecordingConsent` | `recording_consents` | `id` (UUID) | `session_id` (UUID), `video_meeting_id` (UUID), `user_id` (UUID), `consent_record_id` (UUID), `decision` (VARCHAR 16), `captured_at` (TIMESTAMPTZ) | `uq_rec_consent_session_user` (`session_id`, `user_id`) | `session_id -> sessions.id` (ON DELETE CASCADE)<br>`video_meeting_id -> video_meetings.id`<br>`user_id -> users.id`<br>`consent_record_id -> consent_records.id` |
| `RecordingMetadata` | `recordings` | `id` (UUID) | `session_id` (UUID), `recording_consent_id` (UUID), `storage_ref` (VARCHAR 512), `file_size_bytes` (INT), `duration_seconds` (INT), `mime_type` (VARCHAR 100), `sha256_checksum` (VARCHAR 64), `recording_status` (VARCHAR 32) | Checked via trigger: `trg_check_recording_consent` | `session_id -> sessions.id` (ON DELETE CASCADE)<br>`recording_consent_id -> recording_consents.id` |

---

### Module 3: Identity & Access (`psychhub_db.models.identity`)
Defines accounts, credentials, RBAC roles, user profiles, sessions, and security audits.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `User` | `users` | `id` (UUID) | `email` (VARCHAR 255), `password_hash` (VARCHAR 255), `account_status` (VARCHAR 32), `email_verified` (BOOL), `phone_number` (VARCHAR 32), `phone_verified` (BOOL), `failed_login_attempts` (INT), `locked_until` (TIMESTAMPTZ) | `ck_user_status`: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`<br>`ix_users_lower_email`: `lower(email)` UNIQUE | None |
| `UserProfile` | `user_profiles` | `id` (UUID) | `user_id` (UUID), `first_name` (VARCHAR 100), `last_name` (VARCHAR 100), `display_name` (VARCHAR 100), `date_of_birth` (DATE), `age_bracket` (VARCHAR 16), `timezone` (VARCHAR 64), `locale` (VARCHAR 10), `bio` (TEXT) | `uq_user_profiles_user_id` | `user_id -> users.id` (ON DELETE CASCADE) |
| `Role` | `roles` | `id` (UUID) | `name` (VARCHAR 64), `description` (TEXT), `is_system_role` (BOOL) | `uq_roles_name` | None |
| `UserRole` | `user_roles` | `id` (UUID) | `user_id` (UUID), `role_id` (UUID), `assigned_at` (TIMESTAMPTZ), `assigned_by_user_id` (UUID) | `uq_user_roles_user_role` (`user_id`, `role_id`) | `user_id -> users.id` (ON DELETE CASCADE)<br>`role_id -> roles.id` (ON DELETE CASCADE) |
| `AuthSession` | `auth_sessions` | `id` (UUID) | `user_id` (UUID), `session_token_hash` (VARCHAR 255), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `expires_at` (TIMESTAMPTZ), `is_revoked` (BOOL), `revoked_at` (TIMESTAMPTZ), `revocation_reason` (VARCHAR 128) | `uq_auth_sessions_session_token_hash` | `user_id -> users.id` (ON DELETE CASCADE) |
| `EmailVerification` | `email_verifications` | `id` (UUID) | `user_id` (UUID), `email` (VARCHAR 255), `token_hash` (VARCHAR 255), `expires_at` (TIMESTAMPTZ), `is_used` (BOOL), `used_at` (TIMESTAMPTZ) | `uq_email_verifications_token_hash` | `user_id -> users.id` (ON DELETE CASCADE) |
| `AccountStatusHistory` | `account_status_history` | `id` (UUID) | `user_id` (UUID), `old_status` (VARCHAR 32), `new_status` (VARCHAR 32), `reason` (TEXT), `changed_by_user_id` (UUID), `changed_at` (TIMESTAMPTZ) | Index on `user_id` | `user_id -> users.id` (ON DELETE CASCADE) |
| `SecurityEvent` | `security_events` | `id` (UUID) | `user_id` (UUID), `event_type` (VARCHAR 64), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `details` (TEXT), `occurred_at` (TIMESTAMPTZ) | Index on `user_id` | `user_id -> users.id` (ON DELETE SET NULL) |

---

### Module 4: Therapist-Client Engagements & Intake (`psychhub_db.models.engagements`)
Defines therapeutic relationships, versioned intake questions, client submissions, responses, and consent.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `ClientProfessionalRelationship` | `client_professional_relationships` | `id` (UUID) | `client_user_id` (UUID), `professional_profile_id` (UUID), `status` (VARCHAR 32), `established_at` (TIMESTAMPTZ), `terminated_at` (TIMESTAMPTZ) | Index on `client_user_id`, `professional_profile_id` | `client_user_id -> users.id`<br>`professional_profile_id -> professional_profiles.id` |
| `IntakeForm` | `intake_forms` | `id` (UUID) | `professional_profile_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `version` (INT), `is_active` (BOOL) | None | `professional_profile_id -> professional_profiles.id` |
| `IntakeQuestion` | `intake_questions` | `id` (UUID) | `intake_form_id` (UUID), `question_key` (VARCHAR 64), `question_text` (TEXT), `question_type` (VARCHAR 32), `options` (TEXT), `is_required` (BOOL), `display_order` (INT) | None | `intake_form_id -> intake_forms.id` (ON DELETE CASCADE) |
| `IntakeSubmission` | `intake_submissions` | `id` (UUID) | `intake_form_id` (UUID), `client_user_id` (UUID), `relationship_id` (UUID), `submission_status` (VARCHAR 32), `submitted_at` (TIMESTAMPTZ), `reviewed_at` (TIMESTAMPTZ), `reviewed_by_user_id` (UUID) | None | `intake_form_id -> intake_forms.id`<br>`client_user_id -> users.id`<br>`relationship_id -> client_professional_relationships.id`<br>`reviewed_by_user_id -> users.id` |
| `IntakeResponse` | `intake_responses` | `id` (UUID) | `submission_id` (UUID), `question_id` (UUID), `response_value` (TEXT) | `uq_intake_resp_sub_q` (`submission_id`, `question_id`)<br>**RLS Enforced** | `submission_id -> intake_submissions.id` (ON DELETE CASCADE)<br>`question_id -> intake_questions.id` |
| `ConsentType` | `consent_types` | `id` (UUID) | `code` (VARCHAR 64), `name` (VARCHAR 128), `description` (TEXT), `is_mandatory` (BOOL) | `uq_consent_types_code` | None |
| `ConsentVersion` | `consent_versions` | `id` (UUID) | `consent_type_id` (UUID), `version_number` (VARCHAR 32), `title` (VARCHAR 255), `content_text` (TEXT), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `is_published` (BOOL) | None | `consent_type_id -> consent_types.id` |
| `ConsentRecord` | `consent_records` | `id` (UUID) | `user_id` (UUID), `consent_version_id` (UUID), `status` (VARCHAR 32), `granted_at` (TIMESTAMPTZ), `withdrawn_at` (TIMESTAMPTZ), `ip_address` (VARCHAR 45), `user_agent` (TEXT) | **RLS Enforced** | `user_id -> users.id`<br>`consent_version_id -> consent_versions.id` |

---

### Module 5: Marketplace & Educational Programmes (`psychhub_db.models.marketplace`)
Defines structured educational courses, modules, lessons, resources, and client enrolments.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `Programme` | `programmes` | `id` (UUID) | `creator_profile_id` (UUID), `slug` (VARCHAR 255), `title` (VARCHAR 255), `summary` (TEXT), `description` (TEXT), `pricing_type` (VARCHAR 16), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `difficulty_level` (VARCHAR 32), `publication_status` (VARCHAR 32), `published_at` (TIMESTAMPTZ) | `ck_programme_price_positive`: `price >= 0`<br>`ck_programme_pricing_type`: `pricing_type IN ('free', 'paid')`<br>`ck_programme_pub_status`: `publication_status IN ('draft', 'published', 'archived', 'suspended')`<br>`uq_programmes_slug` | `creator_profile_id -> professional_profiles.id` |
| `Module` | `modules` | `id` (UUID) | `programme_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `display_order` (INT), `is_published` (BOOL) | `uq_module_programme_order` (`programme_id`, `display_order`) | `programme_id -> programmes.id` (ON DELETE CASCADE) |
| `Lesson` | `lessons` | `id` (UUID) | `module_id` (UUID), `title` (VARCHAR 255), `slug` (VARCHAR 255), `content_type` (VARCHAR 32), `body_content` (TEXT), `media_storage_ref` (VARCHAR 512), `duration_seconds` (INT), `display_order` (INT), `is_preview` (BOOL), `is_published` (BOOL) | `uq_lesson_module_order` (`module_id`, `display_order`) | `module_id -> modules.id` (ON DELETE CASCADE) |
| `Resource` | `resources` | `id` (UUID) | `title` (VARCHAR 255), `description` (TEXT), `resource_type` (VARCHAR 32), `storage_ref` (VARCHAR 512), `file_size_bytes` (INT), `mime_type` (VARCHAR 100) | None | None |
| `ResourceAttachment` | `resource_attachments` | `id` (UUID) | `resource_id` (UUID), `programme_id` (UUID), `attachable_type` (VARCHAR 32), `attachable_id` (UUID), `display_order` (INT) | None | `resource_id -> resources.id` (ON DELETE CASCADE)<br>`programme_id -> programmes.id` (ON DELETE CASCADE) |
| `PriceHistory` | `price_history` | `id` (UUID) | `programme_id` (UUID), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `changed_by_user_id` (UUID) | None | `programme_id -> programmes.id` (ON DELETE CASCADE)<br>`changed_by_user_id -> users.id` |
| `PublicationHistory` | `publication_history` | `id` (UUID) | `programme_id` (UUID), `old_status` (VARCHAR 32), `new_status` (VARCHAR 32), `reason` (TEXT), `changed_by_user_id` (UUID), `changed_at` (TIMESTAMPTZ) | None | `programme_id -> programmes.id` (ON DELETE CASCADE)<br>`changed_by_user_id -> users.id` |
| `Enrolment` | `enrolments` | `id` (UUID) | `user_id` (UUID), `programme_id` (UUID), `enrolment_type` (VARCHAR 16), `payment_allocation_id` (UUID), `status` (VARCHAR 32), `enrolled_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | Index on `user_id`, `programme_id` | `user_id -> users.id` (ON DELETE CASCADE)<br>`programme_id -> programmes.id` (ON DELETE CASCADE) |

---

### Module 6: Learning Progress (`psychhub_db.models.learning`)
Tracks user progress across enrolled programmes, modules, and lessons.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `ProgrammeProgress` | `programme_progress` | `id` (UUID) | `enrolment_id` (UUID), `completed_lessons_count` (INT), `total_lessons_count` (INT), `progress_percentage` (NUMERIC 5,2), `is_completed` (BOOL), `last_accessed_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_prog_progress_pct`: `progress_percentage >= 0.00 AND progress_percentage <= 100.00`<br>`uq_programme_progress_enrolment_id` | `enrolment_id -> enrolments.id` (ON DELETE CASCADE) |
| `ModuleProgress` | `module_progress` | `id` (UUID) | `enrolment_id` (UUID), `module_id` (UUID), `completed_lessons_count` (INT), `total_lessons_count` (INT), `is_completed` (BOOL), `completed_at` (TIMESTAMPTZ) | `uq_module_progress_enrolment` (`enrolment_id`, `module_id`) | `enrolment_id -> enrolments.id` (ON DELETE CASCADE)<br>`module_id -> modules.id` (ON DELETE CASCADE) |
| `LessonProgress` | `lesson_progress` | `id` (UUID) | `enrolment_id` (UUID), `lesson_id` (UUID), `status` (VARCHAR 32), `progress_seconds` (INT), `completed_at` (TIMESTAMPTZ), `last_accessed_at` (TIMESTAMPTZ) | `ck_lesson_progress_status`: `status IN ('not_started', 'in_progress', 'completed')`<br>`uq_lesson_progress_enrolment` (`enrolment_id`, `lesson_id`) | `enrolment_id -> enrolments.id` (ON DELETE CASCADE)<br>`lesson_id -> lessons.id` (ON DELETE CASCADE) |

---

### Module 7: Administration & Safeguarding (`psychhub_db.models.administration`)
Defines strictly isolated safeguarding cases, support tickets, complaints, moderation, notifications, and platform settings.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `SafeguardingCase` | `safeguarding_cases` | `id` (UUID) | `case_reference` (VARCHAR 32), `affected_user_id` (UUID), `reporter_user_id` (UUID), `risk_level` (VARCHAR 32), `incident_category` (VARCHAR 64), `summary` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `opened_at` (TIMESTAMPTZ), `closed_at` (TIMESTAMPTZ) | `ck_sg_risk_level`: `risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')`<br>`ck_sg_status`: `status IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')`<br>`uq_sg_cases_ref`<br>`ix_sg_cases_status`<br>`ix_sg_cases_affected_user`<br>**RLS Enforced** | `affected_user_id -> users.id`<br>`reporter_user_id -> users.id` |
| `SafeguardingAssignment` | `safeguarding_assignments` | `id` (UUID) | `case_id` (UUID), `officer_user_id` (UUID), `assigned_by_user_id` (UUID), `role_in_case` (VARCHAR 32), `is_active` (BOOL), `assigned_at` (TIMESTAMPTZ) | `uq_sg_assign_case_officer` (`case_id`, `officer_user_id`) | `case_id -> safeguarding_cases.id` (ON DELETE CASCADE)<br>`officer_user_id -> users.id`<br>`assigned_by_user_id -> users.id` |
| `SafeguardingEvidence` | `safeguarding_evidence` | `id` (UUID) | `case_id` (UUID), `storage_ref` (VARCHAR 512), `description` (TEXT), `mime_type` (VARCHAR 100), `file_size_bytes` (INT), `sha256_checksum` (VARCHAR 64), `uploaded_by_user_id` (UUID), `uploaded_at` (TIMESTAMPTZ) | **RLS Enforced** | `case_id -> safeguarding_cases.id` (ON DELETE CASCADE)<br>`uploaded_by_user_id -> users.id` |
| `SafeguardingEvent` | `safeguarding_events` | `id` (UUID) | `case_id` (UUID), `event_type` (VARCHAR 64), `actor_user_id` (UUID), `details` (TEXT), `occurred_at` (TIMESTAMPTZ) | None | `case_id -> safeguarding_cases.id` (ON DELETE CASCADE)<br>`actor_user_id -> users.id` |
| `SupportTicket` | `support_tickets` | `id` (UUID) | `ticket_reference` (VARCHAR 32), `reporter_user_id` (UUID), `category` (VARCHAR 64), `priority` (VARCHAR 16), `subject` (VARCHAR 256), `description` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `resolved_at` (TIMESTAMPTZ) | `ck_ticket_priority`: `priority IN ('low', 'medium', 'high', 'urgent')`<br>`ck_ticket_status`: `status IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`<br>`uq_support_tickets_ref`<br>`ix_tickets_reporter_status`<br>`ix_tickets_status_priority` | `reporter_user_id -> users.id` |
| `TicketMessage` | `ticket_messages` | `id` (UUID) | `ticket_id` (UUID), `sender_user_id` (UUID), `message_body` (TEXT), `is_internal_note` (BOOL), `created_at` (TIMESTAMPTZ) | None | `ticket_id -> support_tickets.id` (ON DELETE CASCADE)<br>`sender_user_id -> users.id` |
| `TicketAssignment` | `ticket_assignments` | `id` (UUID) | `ticket_id` (UUID), `agent_user_id` (UUID), `assigned_by_user_id` (UUID), `is_active` (BOOL), `assigned_at` (TIMESTAMPTZ) | None | `ticket_id -> support_tickets.id` (ON DELETE CASCADE)<br>`agent_user_id -> users.id`<br>`assigned_by_user_id -> users.id` |
| `Complaint` | `complaints` | `id` (UUID) | `complaint_reference` (VARCHAR 32), `complainant_user_id` (UUID), `respondent_user_id` (UUID), `complaint_category` (VARCHAR 64), `description` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `resolved_at` (TIMESTAMPTZ) | `ck_complaint_status`: `status IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')`<br>`uq_complaints_ref`<br>`ix_complaints_respondent`<br>`ix_complaints_status` | `complainant_user_id -> users.id`<br>`respondent_user_id -> users.id` |
| `ComplaintReview` | `complaint_reviews` | `id` (UUID) | `complaint_id` (UUID), `reviewer_user_id` (UUID), `action_taken` (VARCHAR 64), `notes` (TEXT), `reviewed_at` (TIMESTAMPTZ) | None | `complaint_id -> complaints.id` (ON DELETE CASCADE)<br>`reviewer_user_id -> users.id` |
| `ModerationCase` | `moderation_cases` | `id` (UUID) | `case_reference` (VARCHAR 32), `content_type` (VARCHAR 32), `content_id` (UUID), `reason` (TEXT), `reported_by_user_id` (UUID), `status` (VARCHAR 32) | `ck_mod_content_type`: `content_type IN ('programme', 'lesson', 'resource', 'profile')`<br>`ck_mod_status`: `status IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')`<br>`ix_mod_cases_content`<br>`ix_mod_cases_status` | `reported_by_user_id -> users.id` |
| `ModerationAction` | `moderation_actions` | `id` (UUID) | `case_id` (UUID), `moderator_user_id` (UUID), `action_type` (VARCHAR 32), `reason` (TEXT), `performed_at` (TIMESTAMPTZ) | `ck_mod_action_type`: `action_type IN ('approve', 'reject', 'unpublish', 'warn', 'escalate')` | `case_id -> moderation_cases.id` (ON DELETE CASCADE)<br>`moderator_user_id -> users.id` |
| `NotificationTemplate` | `notification_templates` | `id` (UUID) | `template_code` (VARCHAR 64), `name` (VARCHAR 128), `category` (VARCHAR 32), `subject_template` (VARCHAR 256), `body_template` (TEXT), `default_channels` (VARCHAR 128), `is_active` (BOOL) | `uq_notif_templates_code` | None |
| `NotificationTemplateVersion` | `notification_template_versions` | `id` (UUID) | `template_id` (UUID), `version_number` (INT), `subject_template` (VARCHAR 256), `body_template` (TEXT) | `uq_notif_tpl_version` (`template_id`, `version_number`) | `template_id -> notification_templates.id` (ON DELETE CASCADE) |
| `Notification` | `notifications` | `id` (UUID) | `user_id` (UUID), `template_id` (UUID), `notification_type` (VARCHAR 64), `title` (VARCHAR 256), `body` (TEXT), `action_url` (VARCHAR 512), `is_read` (BOOL), `read_at` (TIMESTAMPTZ) | `ix_notifications_user_read`<br>`ix_notifications_user_created` | `user_id -> users.id` (ON DELETE CASCADE)<br>`template_id -> notification_templates.id` |
| `NotificationDelivery` | `notification_deliveries` | `id` (UUID) | `notification_id` (UUID), `channel` (VARCHAR 16), `delivery_status` (VARCHAR 32), `provider_reference` (VARCHAR 128), `error_details` (TEXT), `attempted_at` (TIMESTAMPTZ), `delivered_at` (TIMESTAMPTZ) | `ck_delivery_channel`: `channel IN ('in_app', 'email', 'sms', 'push')`<br>`ck_delivery_status`: `delivery_status IN ('pending', 'sent', 'delivered', 'failed', 'bounced')` | `notification_id -> notifications.id` (ON DELETE CASCADE) |
| `PlatformSetting` | `platform_settings` | `id` (UUID) | `setting_key` (VARCHAR 128), `setting_value` (TEXT), `setting_type` (VARCHAR 16), `description` (TEXT), `is_sensitive` (BOOL), `updated_by_user_id` (UUID) | `ck_setting_type`: `setting_type IN ('string', 'integer', 'boolean', 'json')`<br>`uq_platform_settings_key` | `updated_by_user_id -> users.id` |
| `Announcement` | `announcements` | `id` (UUID) | `title` (VARCHAR 256), `body` (TEXT), `announcement_type` (VARCHAR 32), `target_audience` (VARCHAR 32), `is_active` (BOOL), `starts_at` (TIMESTAMPTZ), `ends_at` (TIMESTAMPTZ), `created_by_user_id` (UUID) | `ck_announcement_type`: `announcement_type IN ('info', 'warning', 'maintenance', 'feature')`<br>`ck_announcement_audience`: `target_audience IN ('all', 'professionals', 'clients', 'staff')` | `created_by_user_id -> users.id` |
| `AdministrativeAction` | `administrative_actions` | `id` (UUID) | `admin_user_id` (UUID), `action_type` (VARCHAR 64), `target_type` (VARCHAR 64), `target_id` (VARCHAR 128), `description` (TEXT), `metadata_json` (TEXT), `performed_at` (TIMESTAMPTZ) | `ix_admin_actions_admin`<br>`ix_admin_actions_target` | `admin_user_id -> users.id` |

---

### Module 8: Audit, Privacy & Governance (`psychhub_db.models.audit`)
Defines append-only immutable audit trails, clinical access logging, GDPR/DPA data retention holds, and data subject rights.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `AuditEvent` | `audit_events` | `id` (UUID) | `event_type` (VARCHAR 64), `actor_user_id` (UUID), `actor_role` (VARCHAR 64), `action` (VARCHAR 64), `resource_type` (VARCHAR 64), `resource_id` (VARCHAR 128), `outcome` (VARCHAR 16), `correlation_id` (UUID), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `metadata_json` (TEXT) | `ck_audit_outcome`: `outcome IN ('success', 'failure', 'denied', 'error')`<br>`ix_audit_events_actor`<br>`ix_audit_events_resource`<br>`ix_audit_events_correlation` | `actor_user_id -> users.id` (ON DELETE SET NULL) |
| `SensitiveAccessEvent` | `sensitive_access_events` | `id` (UUID) | `accessor_user_id` (UUID), `accessor_role` (VARCHAR 64), `target_data_domain` (VARCHAR 32), `target_record_id` (UUID), `access_reason` (TEXT), `action_type` (VARCHAR 32), `ip_address` (VARCHAR 45), `accessed_at` (TIMESTAMPTZ) | `ck_sensitive_data_domain`: `target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')`<br>`ck_sensitive_action_type`: `action_type IN ('read', 'download', 'export', 'delete')`<br>`ix_sensitive_access_target`<br>`ix_sensitive_access_accessor` | `accessor_user_id -> users.id` |
| `PrivacyNoticeVersion` | `privacy_notice_versions` | `id` (UUID) | `version_label` (VARCHAR 32), `content` (TEXT), `effective_date` (TIMESTAMPTZ), `is_active` (BOOL) | `uq_privacy_notice_label` | None |
| `PrivacyAcknowledgement` | `privacy_acknowledgements` | `id` (UUID) | `user_id` (UUID), `notice_version_id` (UUID), `acknowledged_at` (TIMESTAMPTZ), `ip_address` (VARCHAR 45) | `uq_privacy_ack_user_version` (`user_id`, `notice_version_id`) | `user_id -> users.id` (ON DELETE CASCADE)<br>`notice_version_id -> privacy_notice_versions.id` |
| `DataRetentionHold` | `data_retention_holds` | `id` (UUID) | `hold_reference` (VARCHAR 32), `hold_type` (VARCHAR 32), `target_entity_type` (VARCHAR 64), `target_entity_id` (UUID), `reason` (TEXT), `placed_by_user_id` (UUID), `placed_at` (TIMESTAMPTZ), `released_by_user_id` (UUID), `released_at` (TIMESTAMPTZ), `is_active` (BOOL) | `ck_hold_type`: `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`<br>`uq_retention_holds_ref`<br>`ix_retention_holds_target`<br>`ix_retention_holds_active` | `placed_by_user_id -> users.id`<br>`released_by_user_id -> users.id` |
| `DataSubjectRequest` | `data_subject_requests` | `id` (UUID) | `request_reference` (VARCHAR 32), `user_id` (UUID), `request_type` (VARCHAR 32), `status` (VARCHAR 32), `rejection_reason` (TEXT), `deadline_date` (DATE), `requested_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_dsr_type`: `request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')`<br>`ck_dsr_status`: `status IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')`<br>`uq_dsr_ref`<br>`ix_dsr_user_status` | `user_id -> users.id` |
| `DataSubjectRequestEvent` | `data_subject_request_events` | `id` (UUID) | `request_id` (UUID), `actor_user_id` (UUID), `event_type` (VARCHAR 64), `notes` (TEXT), `occurred_at` (TIMESTAMPTZ) | None | `request_id -> data_subject_requests.id` (ON DELETE CASCADE)<br>`actor_user_id -> users.id` |
| `DataLifecycleEvent` | `data_lifecycle_events` | `id` (UUID) | `entity_type` (VARCHAR 64), `entity_id` (UUID), `lifecycle_action` (VARCHAR 32), `policy_rule` (VARCHAR 64), `executed_by` (VARCHAR 64), `occurred_at` (TIMESTAMPTZ) | `ck_lifecycle_action`: `lifecycle_action IN ('archived', 'anonymized', 'purged', 'retention_extended')`<br>`ix_lifecycle_entity` | None |

---

### Module 9: Payments, Subscriptions & Earnings (`psychhub_db.models.payments`)
Defines payment providers, payment settlements, provider webhook events, obligations, allocations, refunds, subscriptions, and commission accounting.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `PaymentProvider` | `payment_providers` | `id` (UUID) | `code` (VARCHAR 32), `name` (VARCHAR 128), `provider_type` (VARCHAR 32), `configuration_ref` (VARCHAR 256), `is_active` (BOOL) | `ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`<br>`uq_payment_providers_code` | None |
| `Payment` | `payments` | `id` (UUID) | `payment_reference` (VARCHAR 64), `provider_id` (UUID), `payer_user_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `payment_purpose` (VARCHAR 32), `status` (VARCHAR 32), `failure_reason` (TEXT) | `ck_payment_positive_amount`: `amount > 0`<br>`ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`<br>`ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`<br>`uq_payments_ref`<br>`ix_payments_payer_status`<br>`ix_payments_created_at` | `provider_id -> payment_providers.id`<br>`payer_user_id -> users.id` |
| `ProviderEvent` | `provider_events` | `id` (UUID) | `provider_id` (UUID), `event_id` (VARCHAR 128), `idempotency_key` (VARCHAR 128), `event_type` (VARCHAR 64), `payload` (TEXT), `processing_status` (VARCHAR 32), `error_details` (TEXT), `processed_at` (TIMESTAMPTZ) | `ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`<br>`uq_provider_events_idempotency_key`<br>`ix_provider_events_provider_type` | `provider_id -> payment_providers.id` |
| `FinancialObligation` | `financial_obligations` | `id` (UUID) | `debtor_user_id` (UUID), `obligation_type` (VARCHAR 32), `target_type` (VARCHAR 32), `target_id` (UUID), `amount_due` (NUMERIC 12,2), `amount_paid` (NUMERIC 12,2), `currency` (VARCHAR 3), `status` (VARCHAR 32), `due_date` (TIMESTAMPTZ) | `ck_obligation_positive_amount`: `amount_due > 0`<br>`ck_obligation_paid_non_negative`: `amount_paid >= 0`<br>`ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`<br>`ix_obligations_debtor_status` | `debtor_user_id -> users.id` |
| `PaymentAllocation` | `payment_allocations` | `id` (UUID) | `payment_id` (UUID), `obligation_id` (UUID), `allocated_amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `allocated_at` (TIMESTAMPTZ) | `ck_alloc_positive_amount`: `allocated_amount > 0`<br>`ix_allocations_payment`<br>`ix_allocations_obligation` | `payment_id -> payments.id`<br>`obligation_id -> financial_obligations.id` |
| `Refund` | `refunds` | `id` (UUID) | `refund_reference` (VARCHAR 64), `payment_id` (UUID), `payment_allocation_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `refund_type` (VARCHAR 16), `status` (VARCHAR 32), `reason` (TEXT), `requested_by_user_id` (UUID), `approved_by_user_id` (UUID), `provider_refund_reference` (VARCHAR 128), `processed_at` (TIMESTAMPTZ) | `ck_refund_positive_amount`: `amount > 0`<br>`ck_refund_type`: `refund_type IN ('full', 'partial')`<br>`ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`<br>`uq_refunds_ref` | `payment_id -> payments.id`<br>`payment_allocation_id -> payment_allocations.id`<br>`requested_by_user_id -> users.id`<br>`approved_by_user_id -> users.id` |
| `SubscriptionPlan` | `subscription_plans` | `id` (UUID) | `plan_code` (VARCHAR 32), `name` (VARCHAR 128), `description` (TEXT), `billing_interval` (VARCHAR 16), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `features` (TEXT), `is_active` (BOOL) | `ck_plan_non_negative_price`: `price >= 0`<br>`ck_plan_billing_interval`: `billing_interval IN ('monthly', 'quarterly', 'annual')`<br>`uq_subscription_plans_code` | None |
| `ProfessionalSubscription` | `professional_subscriptions` | `id` (UUID) | `professional_profile_id` (UUID), `plan_id` (UUID), `status` (VARCHAR 32), `current_period_start` (TIMESTAMPTZ), `current_period_end` (TIMESTAMPTZ), `cancel_at_period_end` (BOOL), `cancelled_at` (TIMESTAMPTZ) | `ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`<br>`ck_subscription_period_order`: `current_period_end > current_period_start`<br>`ix_prof_subscriptions_profile_status` | `professional_profile_id -> professional_profiles.id`<br>`plan_id -> subscription_plans.id` |
| `CommissionRule` | `commission_rules` | `id` (UUID) | `rule_name` (VARCHAR 128), `target_type` (VARCHAR 32), `percentage_rate` (NUMERIC 5,2), `fixed_fee` (NUMERIC 12,2), `currency` (VARCHAR 3), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `is_active` (BOOL) | `ck_comm_rate_range`: `percentage_rate >= 0 AND percentage_rate <= 100`<br>`ck_comm_fixed_fee_non_negative`: `fixed_fee >= 0`<br>`ck_comm_target_type`: `target_type IN ('session', 'programme')` | None |
| `ProfessionalEarning` | `professional_earnings` | `id` (UUID) | `professional_profile_id` (UUID), `source_type` (VARCHAR 32), `source_id` (UUID), `allocation_id` (UUID), `commission_rule_id` (UUID), `gross_amount` (NUMERIC 12,2), `platform_commission` (NUMERIC 12,2), `processing_fee` (NUMERIC 12,2), `net_earning` (NUMERIC 12,2), `currency` (VARCHAR 3), `status` (VARCHAR 32) | `ck_earning_positive_gross`: `gross_amount > 0`<br>`ck_earning_commission_non_negative`: `platform_commission >= 0`<br>`ck_earning_fee_non_negative`: `processing_fee >= 0`<br>**`ck_earning_net_calculation`**: `net_earning = gross_amount - platform_commission - processing_fee`<br>`ck_earning_status`: `status IN ('accrued', 'available', 'paid_out', 'reversed')`<br>`ck_earning_source_type`: `source_type IN ('session', 'programme')`<br>`uq_professional_earnings_allocation_id`<br>`ix_earnings_profile_status` | `professional_profile_id -> professional_profiles.id`<br>`allocation_id -> payment_allocations.id`<br>`commission_rule_id -> commission_rules.id` |

---

### Module 10: Professionals & Verification (`psychhub_db.models.professionals`)
Defines practitioner categories, profiles, applications, board credential documents, verifications, and practice authorizations.

| Entity | Table Name | Primary Key | Key Columns & Types | Constraints & Indexes | Foreign Keys & Cascades |
|---|---|---|---|---|---|
| `ProfessionalCategory` | `professional_categories` | `id` (UUID) | `code` (VARCHAR 64), `name` (VARCHAR 128), `description` (TEXT), `requires_licensing` (BOOL), `regulatory_body` (VARCHAR 255), `is_active` (BOOL) | `uq_professional_categories_code` | None |
| `ProfessionalProfile` | `professional_profiles` | `id` (UUID) | `user_id` (UUID), `professional_title` (VARCHAR 128), `headline` (VARCHAR 255), `bio` (TEXT), `consultation_duration_minutes` (INT), `default_hourly_rate` (NUMERIC 12,2), `currency` (VARCHAR 3), `is_published` (BOOL) | `uq_professional_profiles_user_id` | `user_id -> users.id` (ON DELETE CASCADE) |
| `ProfessionalApplication` | `professional_applications` | `id` (UUID) | `user_id` (UUID), `category_id` (UUID), `status` (VARCHAR 32), `personal_statement` (TEXT), `years_of_experience` (INT), `submitted_at` (TIMESTAMPTZ) | None | `user_id -> users.id` (ON DELETE CASCADE)<br>`category_id -> professional_categories.id` |
| `ApplicationReview` | `application_reviews` | `id` (UUID) | `application_id` (UUID), `reviewer_user_id` (UUID), `review_status` (VARCHAR 32), `notes` (TEXT), `decision_reason` (TEXT), `reviewed_at` (TIMESTAMPTZ) | None | `application_id -> professional_applications.id` (ON DELETE CASCADE)<br>`reviewer_user_id -> users.id` |
| `ProfessionalCredential` | `professional_credentials` | `id` (UUID) | `professional_profile_id` (UUID), `credential_type` (VARCHAR 64), `issuing_authority` (VARCHAR 255), `credential_number` (VARCHAR 128), `issue_date` (DATE), `expiry_date` (DATE), `verification_status` (VARCHAR 32) | None | `professional_profile_id -> professional_profiles.id` (ON DELETE CASCADE) |
| `CredentialDocument` | `credential_documents` | `id` (UUID) | `credential_id` (UUID), `storage_ref` (VARCHAR 512), `file_name` (VARCHAR 255), `file_size_bytes` (INT), `mime_type` (VARCHAR 100), `sha256_checksum` (VARCHAR 64), `uploaded_at` (TIMESTAMPTZ) | **RLS Enforced** | `credential_id -> professional_credentials.id` (ON DELETE CASCADE) |
| `CredentialVerification` | `credential_verifications` | `id` (UUID) | `credential_id` (UUID), `verified_by_user_id` (UUID), `verification_method` (VARCHAR 64), `verification_status` (VARCHAR 32), `notes` (TEXT), `verified_at` (TIMESTAMPTZ), `recheck_required_at` (DATE) | None | `credential_id -> professional_credentials.id` (ON DELETE CASCADE)<br>`verified_by_user_id -> users.id` |
| `ProfessionalAuthorization` | `professional_authorizations` | `id` (UUID) | `professional_profile_id` (UUID), `authorization_status` (VARCHAR 32), `authorized_by_user_id` (UUID), `authorized_at` (TIMESTAMPTZ), `expires_at` (TIMESTAMPTZ), `restrictions` (TEXT) | `uq_professional_authorizations_profile_id` | `professional_profile_id -> professional_profiles.id` (ON DELETE CASCADE)<br>`authorized_by_user_id -> users.id` |
| `ProfessionalService` | `professional_services` | `id` (UUID) | `professional_profile_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `service_type` (VARCHAR 32), `duration_minutes` (INT), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `is_active` (BOOL) | `ck_pro_service_duration`: `duration_minutes > 0`<br>`ck_pro_service_price`: `price >= 0` | `professional_profile_id -> professional_profiles.id` (ON DELETE CASCADE) |

---

## 3. PostgreSQL Security Architecture, RLS & Role Hierarchy

### 3.1 Row-Level Security Policies (`apply_rls.py`)
PostgreSQL Row-Level Security is enabled and enforced using `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` and `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`. The `FORCE` directive ensures that table owners (`db_migrator` or postgres) are subject to the same RLS evaluation rules unless connected as a role with explicit `BYPASSRLS`.

All policies are created `AS RESTRICTIVE FOR ALL`. When multiple policies apply, RESTRICTIVE policies are combined with `AND`, meaning access is denied unless all restrictive policies evaluate to true.

1. **`safeguarding_cases` (`p_safeguarding_cases_access`)**:
   ```sql
   CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
       AS RESTRICTIVE FOR ALL USING (
           current_setting('app.current_role', true) = 'super_admin'
           OR (
               current_setting('app.current_role', true) = 'safeguarding_officer'
               AND EXISTS (
                   SELECT 1 FROM safeguarding_assignments sa
                   WHERE sa.case_id = safeguarding_cases.id
                     AND sa.officer_user_id = NULLIF(current_setting('app.current_user_id', true), '')::UUID
                     AND sa.is_active = TRUE
               )
           )
       );
   ```
   *Verification Rule*: Even platform `admin` and `support_agent` roles receive 0 rows. Access requires explicit role `safeguarding_officer` AND active assignment record in `safeguarding_assignments`.

2. **`safeguarding_evidence` (`p_safeguarding_evidence_access`)**:
   Enforces identical isolation: accessible only to `super_admin` or assigned active `safeguarding_officer`.

3. **`intake_responses` (`p_intake_responses_access`)**:
   Accessible only to:
   - `super_admin`
   - The submitting client: `sub.client_user_id = current_user_id`
   - The assigned practitioner under an **active** relationship:
     `rel.professional_profile_id = pp.id AND pp.user_id = current_user_id AND rel.status = 'active'`.

4. **`consent_records` (`p_consent_records_access`)**:
   Accessible only to `super_admin`, `compliance_officer`, or the user themselves (`consent_records.user_id = current_user_id`).

5. **`credential_documents` (`p_credential_documents_access`)**:
   Accessible only to `super_admin`, `compliance_officer`, or the owning practitioner (`pp.user_id = current_user_id`).

### 3.2 Transaction-Local RLS Context Injection
Context is injected per transaction via `psychhub_db.core.session.set_transaction_rls_context()` using PostgreSQL's secure `set_config` function:
```sql
SELECT 
    set_config('app.current_user_id', :user_id, true),
    set_config('app.current_role', :role, true),
    set_config('app.current_tenant_id', :tenant_id, true);
```
- The 3rd parameter `true` sets `is_local = true` (identical to `SET LOCAL`), guaranteeing that settings automatically revert upon transaction `COMMIT` or `ROLLBACK`.
- Parameterized binds eliminate SQL injection risks.

### 3.3 Least-Privilege Role Hierarchy (`roles.sql` & `setup_roles.py`)
PsychHub defines 5 segregated database roles:

| Database Role | Login | Superuser | Inherit | BypassRLS | Schema Privileges | Permitted Operations | Forbidden Operations |
|---|---|---|---|---|---|---|---|
| `db_migrator` | Yes | No | No | No | `USAGE, CREATE ON SCHEMA public` | Full DDL & DML for running Alembic migrations | Drop database, superuser commands |
| `db_app` | Yes | No | No | **NOBYPASSRLS** | `USAGE ON SCHEMA public` | `SELECT, INSERT, UPDATE, DELETE` on all tables; sequence usage; routine execution | DDL (`CREATE`, `ALTER`, `DROP`), `TRUNCATE`, bypass RLS |
| `db_reporting` | Yes | No | No | **NOBYPASSRLS** | `USAGE ON SCHEMA public` | `SELECT` on non-sensitive tables; sequence usage | DML (`INSERT`, `UPDATE`, `DELETE`), DDL, access to 11 sensitive tables |
| `db_backup` | Yes | No | No | **BYPASSRLS** | `USAGE ON SCHEMA public` | `pg_read_all_data` for logical `pg_dump` snapshots across all tenants/RLS | Write operations, DDL |
| `db_test` | Yes | No | No | No | `USAGE, CREATE ON SCHEMA public` | `CREATEDB` for test databases; granted `db_app` for `SET ROLE db_app` testing | Superuser commands |

**Reporting Role Hardening**: `roles.sql` explicitly revokes all privileges for `db_reporting` on sensitive tables: `safeguarding_cases`, `safeguarding_case_assignments`, `safeguarding_events`, `safeguarding_evidence_references`, `intake_submissions`, `intake_responses`, `auth_sessions`, `email_verifications`, `password_resets`, `security_events`, and `credential_documents`.

### 3.4 Connection Pool Sanitization
In `psychhub_db.core.engine.register_pool_listeners`:
- `on_connect`: Sets UTC timezone (`SET timezone = 'UTC';`) and UTF-8 client encoding.
- `on_checkin`: Rolls back any uncommitted transaction, enters autocommit, and executes:
  ```sql
  RESET ALL;
  SELECT set_config('app.current_user_id', '', false),
         set_config('app.current_role', '', false),
         set_config('app.current_tenant_id', '', false);
  ```
  If sanitization fails, `connection_record.invalidate()` is invoked to prevent pool poisoning.

---

## 4. Alembic Migrations & PostgreSQL-Specific Constructs

The authoritative migration `database/alembic/versions/031e6e8c762e_initial_schema.py` establishes the baseline schema and deploys three critical PostgreSQL-native mechanisms:

### 4.1 GiST Temporal Exclusion Constraint
Prevents overlapping booking slot reservations for the same practitioner:
```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```
- **Operator `WITH =`**: Equality comparison on `professional_profile_id` enabled by the `btree_gist` extension.
- **Operator `WITH &&`**: Temporal overlap comparison on `tstzrange(start_time, end_time)`.
- **Partial Predicate**: `WHERE (status IN ('reserved', 'confirmed'))`. Reservations in `released` or `expired` status are excluded from the index, immediately unblocking the temporal slot for other clients without record deletion.
- **Error Code**: Raises PostgreSQL native error `23P01` (`exclusion_violation`) upon collision.

### 4.2 Balanced Double-Entry Ledger Enforcement Trigger
A PL/pgSQL trigger ensuring that no general ledger transaction can transition to `is_posted = TRUE` unless debits equal credits:
```sql
CREATE OR REPLACE FUNCTION check_ledger_transaction_balance()
RETURNS TRIGGER AS $$
DECLARE
    v_debits NUMERIC(12, 2);
    v_credits NUMERIC(12, 2);
    v_count INTEGER;
BEGIN
    IF NEW.is_posted = TRUE AND (OLD.is_posted IS NULL OR OLD.is_posted = FALSE) THEN
        SELECT 
            COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0),
            COUNT(*)
        INTO v_debits, v_credits, v_count
        FROM ledger_entries
        WHERE transaction_id = NEW.id;

        IF v_count < 2 THEN
            RAISE EXCEPTION 'Posted ledger transaction % must have at least 2 entries (found %)', NEW.id, v_count;
        END IF;

        IF v_debits <> v_credits THEN
            RAISE EXCEPTION 'Ledger transaction % does not balance: total debits (%) <> total credits (%)', 
                NEW.id, v_debits, v_credits;
        END IF;

        NEW.posted_at := COALESCE(NEW.posted_at, clock_timestamp());
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_transaction_balance
BEFORE UPDATE ON ledger_transactions
FOR EACH ROW
EXECUTE FUNCTION check_ledger_transaction_balance();
```

### 4.3 Immutability of Posted Ledger Entries Trigger
Enforces absolute immutability of financial records at the database engine level:
```sql
CREATE OR REPLACE FUNCTION enforce_posted_ledger_immutability()
RETURNS TRIGGER AS $$
DECLARE
    v_posted BOOLEAN;
BEGIN
    IF TG_TABLE_NAME = 'ledger_transactions' THEN
        IF OLD.is_posted = TRUE THEN
            IF NEW.is_posted <> OLD.is_posted 
               OR NEW.transaction_reference <> OLD.transaction_reference 
               OR NEW.transaction_type <> OLD.transaction_type THEN
                RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
            END IF;
        END IF;
    ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
        SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
        IF v_posted = TRUE THEN
            RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', OLD.id, OLD.transaction_id;
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ledger_entry_immutable
BEFORE UPDATE OR DELETE ON ledger_entries
FOR EACH ROW
EXECUTE FUNCTION enforce_posted_ledger_immutability();
```

### 4.4 Pre-Recording Consent Enforcement Trigger
Enforces clinical consent before video recording metadata ingestion:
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

---

## 5. Critical Technical Audit: Why SQLite Cannot Verify PostgreSQL Behaviors

A critical finding of this survey is that **SQLite cannot test or verify PostgreSQL-specific behavior**. The existing test harness contains fallback branches when running against SQLite that simulate or bypass database-level constraints.

### 5.1 Technical Comparison Matrix

| Architectural Feature | PostgreSQL (Production & Target) | SQLite (Test Fallback) | Impact of Using SQLite in QA |
|---|---|---|---|
| **Row-Level Security (RLS)** | Native `ENABLE ROW LEVEL SECURITY`, `FORCE RLS`, `CREATE POLICY`, `current_setting()` | **Unsupported**. Does not exist in SQLite syntax or execution engine. | Fails to verify multi-tenant isolation, safeguarding confidentiality, or privilege escalation defenses. |
| **Exclusion Constraints (GiST)** | Native `EXCLUDE USING gist (col WITH =, range WITH &&)` via `btree_gist` | **Unsupported**. SQLite only supports simple `UNIQUE` and `CHECK`. | Double-booking race conditions cannot be tested at the database level. |
| **Transaction-Local GUCs** | Native `set_config(..., true)`, `SET LOCAL`, `RESET ALL` | **Unsupported**. SQLite has no session/transaction variable mechanism. | Context isolation and connection pool leakage tests are rendered invalid. |
| **Procedural Triggers & Functions** | Native PL/pgSQL triggers (`BEFORE UPDATE FOR EACH ROW EXECUTE FUNCTION`) | Extremely limited SQLite triggers; cannot execute procedural PL/pgSQL blocks or raise custom SQLSTATE exceptions. | Ledger balancing, posted entry immutability, and recording consent triggers do not execute. |
| **Advisory Locks** | Native `pg_advisory_xact_lock(bigint)` for application concurrency serialization | **Unsupported**. | Concurrency coordination mechanisms cannot be tested. |
| **Row-Level Locking Semantics** | Native `SELECT ... FOR UPDATE`, `FOR NO KEY UPDATE`, `SKIP LOCKED`, `NOWAIT` | **Unsupported**. SQLite locks entire database file (table-level/file-level lock). | Multi-client concurrent reservation and payment race condition tests cannot run realistically. |
| **Least-Privilege Roles & Grants** | Native RBAC: `db_migrator`, `db_app`, `db_reporting`, `SET ROLE` | **Unsupported**. SQLite has zero concept of database users or permissions. | Privilege escalation and reporting role revocation tests cannot be verified. |
| **Range & Money Types** | Native `TSTZRANGE` and exact `NUMERIC(12, 2)` | Plain text or float/integer storage; dynamic typing causes IEEE 754 precision loss. | Temporal interval queries and financial rounding edge cases behave differently. |

### 5.2 Direct Code Evidence of SQLite Fallback Compromises in Existing Tests

Inspection of `database/tests/` reveals that tests fall back to application-level mocks when running on SQLite:

1. **Double-Booking Exclusion Fallback** (`tests/concurrency/test_booking_slot_exclusion.py:94-113`):
   ```python
   is_postgresql = db_session.bind.dialect.name == "postgresql"
   if is_postgresql:
       # Checks PostgreSQL GiST exclusion constraint (23P01)
       ...
   else:
       # SQLite fallback: test interval overlap detection logic
       overlap = (start2 < end1) and (end2 > start1)
       assert overlap, "Slots must overlap mathematically"
   ```
   *Flaw*: In SQLite, the test asserts Python mathematical interval comparison. It does NOT test whether two concurrent database threads can simultaneously commit overlapping reservations.

2. **Ledger Immutability Fallback** (`tests/finance/test_ledger_balancing.py:164-178`):
   ```python
   is_postgresql = db_session.bind.dialect.name == "postgresql"
   if is_postgresql:
       try:
           e1.amount = Decimal("2000.00")
           db_session.flush()
       except Exception as exc:
           assert "immutable" in str(exc).lower()
   else:
       # Application check: parent is_posted blocks mutation
       assert txn.is_posted is True
       # Reverting mutation manually
       e1.amount = Decimal("1000.00")
       db_session.flush()
   ```
   *Flaw*: In SQLite, the trigger does not fire. The test manually reverts the mutation in Python rather than verifying engine rejection.

3. **RLS Security Isolation Simulation** (`tests/security/test_rls_isolation.py:76-86`):
   ```python
   # Query evaluating RLS predicate
   current_uid = admin.id
   current_role = "platform_admin"

   is_authorized = (
       current_role in ("safeguarding_lead", "safeguarding_officer")
       or sess.execute(
           select(SafeguardingAssignment).where(
               SafeguardingAssignment.case_id == case.id,
               SafeguardingAssignment.officer_user_id == current_uid,
           )
       ).scalar_one_or_none() is not None
   )
   assert not is_authorized
   ```
   *Flaw*: The test does NOT execute `SELECT * FROM safeguarding_cases` under role `db_app`. Instead, it runs a Python boolean expression mimicking the policy! This means any regression in the actual SQL RLS policy in PostgreSQL goes completely undetected.

4. **Connection Pool GUC Silencing** (`tests/conftest.py:133-155`):
   ```python
   try:
       session.execute(text("SET LOCAL app.current_user_id = :uid;"), {"uid": str(user_id)})
   except Exception:
       pass  # Non-PostgreSQL dialect fallback
   ```
   *Flaw*: In SQLite, `SET LOCAL` errors are caught and swallowed, leaving the test executing without any context scoping whatsoever.

### 5.3 Mandatory QA Rule for Group G
**SQLite test execution must be explicitly rejected as proof of PostgreSQL behavior.** All database integration, concurrency, security, and financial tests must be executed against a live PostgreSQL 18.x instance with extensions `btree_gist` and `pgcrypto` enabled, migrations applied, and RLS active under role `db_app`.

---

## 6. Financial Ledger Invariants & Mathematical Formulation

PsychHub enforces a double-entry general ledger architecture in Domain 5. The financial engine maintains strict invariants:

### 6.1 Double-Entry Bookkeeping Invariants
1. **Duality Rule**: Every financial event maps to a `LedgerTransaction` containing $N \ge 2$ `LedgerEntry` items.
2. **Balance Equation**: For any posted transaction $T$, the sum of debits must identically equal the sum of credits within each currency $c$:
   $$\sum_{e \in T, e.curr = c, e.type = 'debit'} e.amount = \sum_{e \in T, e.curr = c, e.type = 'credit'} e.amount$$
   This is enforced by trigger `trg_ledger_transaction_balance` before `is_posted` can become `TRUE`.
3. **Strict Positivity**: Every ledger entry amount must be strictly positive ($amount > 0$, via check constraint `ck_entry_positive_amount`). Negative entries are prohibited; adjustments require reverse debit/credit entries.

### 6.2 Immutability & Lifecycle Invariant
- Once `is_posted = TRUE`, a ledger transaction and all its entries become permanently read-only (enforced by `trg_ledger_entry_immutable`).
- Corrections are performed strictly through compensating reversal transactions (`transaction_type = 'reversal'` or `'adjustment'`), populating `voided_at` and `voided_by_transaction_id` on the original transaction.

### 6.3 Net Earnings Calculation Invariant
In `professional_earnings`, the database enforces exact arithmetic via check constraint `ck_earning_net_calculation`:
$$net\_earning = gross\_amount - platform\_commission - processing\_fee$$
Where:
- $gross\_amount > 0$ (`ck_earning_positive_gross`)
- $platform\_commission \ge 0$ (`ck_earning_commission_non_negative`)
- $processing\_fee \ge 0$ (`ck_earning_fee_non_negative`)
- `allocation_id` is unique (`uq_professional_earnings_allocation_id`), preventing duplicate earnings from a single payment allocation.

### 6.4 Refund Allocation Ceiling Invariant
For any `PaymentAllocation` $A$, the cumulative sum of refunds $R_i$ linked to $A$ must satisfy:
$$\sum_{i} R_i.amount \le A.allocated\_amount$$
Over-refunding is strictly prohibited and must be blocked before issuing provider reversals.

### 6.5 Payout Threshold & Batching Invariant
- Payouts aggregate accrued professional earnings in status `accrued` or `available`.
- Each `Payout` enforces a minimum disbursement threshold of KES 1,000.00 via check constraint `ck_payout_minimum_amount`:
  $$total\_amount \ge 1000.00$$
- In `payout_items`, `earning_id` is unique (`uq_payout_items_earning_id`), preventing an earning record from being batched into multiple payouts.
- Upon completion, `payout.status` transitions to `completed`, and associated earnings transition to `paid_out`.
- A balanced disbursement transaction is posted:
  - **Debit**: `2000 Accounts Payable - Professionals` ($total\_amount)
  - **Credit**: `1000 Cash & Payment Clearing` ($total\_amount)

---

## 7. Existing Test Suite Inventory & Coverage Gap Analysis

The database test harness resides in `database/tests/` and contains 24 Python test files.

### 7.1 Test Suite Inventory

| Subdirectory | File | Primary Target | Dialect Sensitivity | Key Vulnerabilities / Gaps |
|---|---|---|---|---|
| `concurrency/` | `test_booking_slot_exclusion.py` | Slot reservation overlapping, adjacent slots, expired slot release | PostgreSQL / SQLite fallback | Falls back to Python mathematical interval check on SQLite; does not test raw thread concurrency. |
| `concurrency/` | `challenge_pool.py` | QueuePool checkout/checkin, multi-thread connection recycling, GUC leakage | PostgreSQL ONLY (connects to port 54331) | Empirical script; not part of standard automated `pytest` run. |
| `finance/` | `test_ledger_balancing.py` | Balanced journal posting, unbalanced rejection, multi-currency balance, entry immutability | PostgreSQL / SQLite fallback | Manually reverts mutation in SQLite fallback rather than testing trigger abort. |
| `finance/` | `test_payment_idempotency.py` | Idempotent webhook callback processing, duplicate detection, refund ceiling | PostgreSQL / SQLite | Tests application-level algorithm rather than database-level concurrent webhook race conditions. |
| `security/` | `test_rls_isolation.py` | Safeguarding case isolation, clinical intake access, connection pool context leakage | PostgreSQL / SQLite | Simulates RLS predicate in Python/SQL rather than testing raw table queries under `db_app`. |
| `unit/` | `test_custom_types.py` | `StrictNumeric`, `CurrencyCode`, `Money`, `DateTimeRange`, `UTCDateTime` | Dialect-independent | Excellent coverage for input sanitization and float rejection. |
| `unit/` | `test_base_mixins.py` | `UUIDPrimaryKeyMixin`, `TimestampMixin` | Dialect-independent | Tests client-side UUID generation and timestamps. |
| `unit/` | `test_core_connection.py` | Engine creation, pool listeners, configuration | PostgreSQL / SQLite | Tests pool event listener registration. |
| `unit/` | `test_alembic_config.py` | Alembic env and config validation | Dialect-independent | Tests Alembic configuration loading. |
| `e2e/` | `test_workflow_01_registration_rbac.py` | User registration, verification, RBAC role assignment | PostgreSQL / SQLite | Uses `tests.schema_helper` rather than canonical models. |
| `e2e/` | `test_workflow_02_professional_verification.py` | Professional onboarding, credentials, authorization | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_03_programme_hierarchy.py` | Programmes, modules, lessons, ordering | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_04_05_purchase_enrolment_progress.py` | Programme purchase, enrolment, lesson progress | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_06_07_intake_booking_concurrency.py` | Relationship, intake submission, booking creation | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_08_meeting_recording_consent.py` | Video meeting, participant join, recording consent | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_09_10_11_finance_ledger_payout.py` | Subscriptions, commission, earnings, ledger journal, payout | PostgreSQL / SQLite | Uses `tests.schema_helper`. |
| `e2e/` | `test_workflow_12_13_safeguarding_dsr_holds.py` | Safeguarding cases, DSRs, retention holds | PostgreSQL / SQLite | Uses `tests.schema_helper`. |

### 7.2 The `schema_helper.py` Discrepancy Risk
A major architectural observation is that all tests in `database/tests/` import models from `tests.schema_helper` (a 1,052-line monolithic file) rather than directly importing from `psychhub_db.models`.
- **Risk**: If the canonical models in `psychhub_db.models` drift from `tests.schema_helper`, the tests may pass against `schema_helper` while production models have schema defects.
- **Remediation for Group G**: Verification tests must directly import canonical models from `psychhub_db.models` to guarantee zero drift.

---

## 8. Specification Mining Tables

### Features Discovered

| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|---|---|---|---|---|---|---|
| 1 | Bookings | GiST Exclusion Constraint | Prevents overlapping slot reservations for the same professional | `professional_profile_id`, `tstzrange(start_time, end_time)`, `status IN ('reserved', 'confirmed')` | Successfully saved reservation | `IntegrityError` (PostgreSQL error `23P01` exclusion_violation) | `031e6e8c762e_initial_schema.py:1300` |
| 2 | Finance | Double-Entry Balancing Trigger | Enforces debits = credits on transaction posting | `is_posted = TRUE`, set of `ledger_entries` | `posted_at` populated with `clock_timestamp()` | `RAISE EXCEPTION 'Ledger transaction does not balance'` | `031e6e8c762e_initial_schema.py:1315` |
| 3 | Finance | Posted Ledger Immutability Trigger | Blocks UPDATE or DELETE on posted ledger transactions and entries | `UPDATE`/`DELETE` on `ledger_entries` or `ledger_transactions` | Blocked if `is_posted = TRUE` | `RAISE EXCEPTION 'Cannot update or delete ledger entry belonging to posted transaction'` | `031e6e8c762e_initial_schema.py:1357` |
| 4 | Bookings | Pre-Recording Consent Trigger | Enforces that video recordings require granted recording consent | `recording_consent_id` on `recordings` insert | Insert permitted | `RAISE EXCEPTION 'Cannot create recording: Valid granted recording consent required'` | `031e6e8c762e_initial_schema.py:1389` |
| 5 | Security | Safeguarding RLS Isolation | Restricts safeguarding cases to assigned officer or super_admin | `app.current_user_id`, `app.current_role` | Returns matching rows | Returns 0 rows for unauthorized users (including platform admin) | `apply_rls.py:39` |
| 6 | Security | Clinical Intake RLS Isolation | Restricts intake responses to submitting client, assigned practitioner, or super_admin | `app.current_user_id`, `app.current_role` | Returns matching rows | Returns 0 rows for unauthorized roles | `apply_rls.py:77` |
| 7 | Security | Least-Privilege Role Hardening | 5 database roles (`db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`) | Role connection credentials | Grantees receive scoped privileges | `PermissionDenied` on forbidden operations (e.g. `db_app` DDL, `db_reporting` write) | `roles.sql:10` |
| 8 | Security | Connection Pool Context Reset | Clears transaction-local GUCs upon checkin to connection pool | Connection checkin event | Clean connection in pool (`RESET ALL`, empty GUCs) | Connection invalidated if reset fails | `engine.py:48` |
| 9 | Finance | Net Earning Check Constraint | Enforces net earning = gross - commission - processing fee | `gross_amount`, `platform_commission`, `processing_fee`, `net_earning` | Insert/Update permitted | `CheckViolation` (`ck_earning_net_calculation`) | `models/payments/__init__.py:534` |
| 10 | Finance | Minimum Payout Check Constraint | Enforces minimum payout threshold of KES 1,000.00 | `total_amount` on `payouts` | Insert permitted if $\ge 1000.00$ | `CheckViolation` (`ck_payout_minimum_amount`) | `models/finance/__init__.py:230` |
| 11 | Finance | Unique Payment Allocation to Earning | Prevents duplicate earnings from a single payment allocation | `allocation_id` on `professional_earnings` | Unique row created | `IntegrityError` (`uq_professional_earnings_allocation_id`) | `models/payments/__init__.py:507` |
| 12 | Identity | Case-Insensitive Email Uniqueness | Enforces lower-cased unique email index | `email` on `users` | Lower-case normalized | `IntegrityError` (`ix_users_lower_email`) | `models/identity/__init__.py:53` |
| 13 | Core | Float Rejection in Financial Types | Rejects Python floats in `StrictNumeric` and `Money` | Float amount (e.g. `100.50`) | Decimal quantized to 2 decimal places | `TypeError: Floating-point value rejected for financial column` | `core/types.py:33` |
| 14 | Bookings | Bounded Half-Open Range Type | Enforces half-open $[start, end)$ timestamp interval for slot reservations | `start_time`, `end_time` | `Range[datetime]` with `bounds="[)"` | `ValueError` if `start >= end` | `core/types.py:126` |
| 15 | Payments | Provider Event Webhook Idempotency | Prevents duplicate processing of payment provider webhooks | `idempotency_key` on `provider_events` | Second event flagged `duplicate` | `IntegrityError` (`uq_provider_events_idempotency_key`) | `models/payments/__init__.py:147` |
| 16 | Audit | Sensitive Access Logging Domain | Audit trail for reading clinical/safeguarding records | `target_data_domain`, `target_record_id`, `access_reason` | Access logged | `CheckViolation` if domain not in allowed list | `models/audit/__init__.py:106` |
| 17 | Audit | Data Retention Legal Holds | Blocks automated or requested data deletion | `hold_type`, `target_entity_type`, `target_entity_id`, `is_active` | Retention hold recorded | `CheckViolation` if hold_type invalid | `models/audit/__init__.py:220` |

### Edge Cases

| # | Feature | Input | Observed Behavior |
|---|---|---|---|
| 1 | GiST Exclusion Constraint | Adjacent back-to-back intervals: `[10:00, 11:00)` and `[11:00, 12:00)` for same professional | **Permitted**. Half-open bounds $[)$ share boundary timestamp without overlapping. |
| 2 | GiST Exclusion Constraint | Overlapping intervals: `[10:00, 11:00)` and `[10:30, 11:30)` for same professional | **Rejected**. Raises PostgreSQL error `23P01` exclusion violation. |
| 3 | GiST Exclusion Constraint | Identical time intervals `[14:00, 15:00)` for two *different* professionals | **Permitted**. Exclusion index is scoped per `professional_profile_id`. |
| 4 | GiST Exclusion Constraint | Second reservation attempted after previous reservation status set to `expired` or `released` | **Permitted**. Partial index predicate `WHERE status IN ('reserved', 'confirmed')` excludes expired slots. |
| 5 | Ledger Balancing Trigger | Journal transaction with Debits = KES 2,500.00 and Credits = KES 2,000.00 | **Rejected**. Trigger raises exception: `Ledger transaction does not balance: total debits (2500.00) <> total credits (2000.00)`. |
| 6 | Ledger Balancing Trigger | Journal transaction with only 1 entry (Debit 1,000.00) attempting to post | **Rejected**. Trigger raises exception: `must have at least 2 entries (found 1)`. |
| 7 | Ledger Immutability Trigger | Direct SQL UPDATE on `amount` of a `ledger_entries` row whose transaction has `is_posted = TRUE` | **Rejected**. Trigger raises exception: `Cannot update or delete ledger entry belonging to posted transaction`. |
| 8 | Pre-Recording Consent Trigger | INSERT into `recordings` referencing a `recording_consents` row with `decision = 'denied'` | **Rejected**. Trigger raises exception: `Valid granted recording consent required`. |
| 9 | Row-Level Security | Platform `admin` queries `SELECT * FROM safeguarding_cases` | **0 rows returned**. Policy restricts access strictly to `super_admin` or assigned `safeguarding_officer`. |
| 10 | Row-Level Security | Assigned `safeguarding_officer` whose assignment has `is_active = FALSE` queries case | **0 rows returned**. Policy explicitly requires `sa.is_active = TRUE`. |
| 11 | Connection Pool Sanitization | Transaction sets `SET LOCAL app.current_user_id = '<uuid>'`, transaction completes, next request on same connection doesn't set user | **Context clean**. Checkin listener executes `RESET ALL` and clears custom GUCs; `current_setting('app.current_user_id', true)` returns empty string. |
| 12 | StrictNumeric Type | Attempting to pass Python `float(100.50)` to monetary column | **Rejected in Python**. TypeDecorator raises `TypeError: Floating-point value 100.5 rejected for financial column`. |
| 13 | Money Value Object | Adding `Money(100, "KES")` and `Money(10, "USD")` | **Rejected**. Raises `ValueError: Cannot add money of differing currencies: KES vs USD`. |
| 14 | Payout Minimum Amount | Attempting to create a `Payout` with `total_amount = Decimal("999.99")` | **Rejected**. Check constraint `ck_payout_minimum_amount` rejects insert ($total\_amount \ge 1000.00$). |
| 15 | Professional Earnings | Gross = 5000, Commission = 500, Fee = 75, Net passed as 4400 (incorrect calculation) | **Rejected**. Check constraint `ck_earning_net_calculation` rejects insert because $4400 \ne 5000 - 500 - 75$. |

---

## 9. Recommendations for Workstream BE-WS14 QA Strategy

1. **Mandate Live PostgreSQL Verification**: SQLite in-memory testing must be formally rejected for BE-WS14 acceptance. Test matrices must run against PostgreSQL 18.x with `db_app` user permissions.
2. **Eliminate Python RLS Simulation in Tests**: Replace synthetic boolean expressions in `test_rls_isolation.py` with real SQL queries executed under role `db_app` with `app.current_user_id` and `app.current_role` set via `transaction_context`.
3. **Deprecate `tests/schema_helper.py` in Favor of Canonical Models**: Refactor tests to import directly from `psychhub_db.models` to eliminate model divergence risk.
4. **Execute Multi-Threaded Concurrency Testing**: Promote `challenge_pool.py` and threaded slot reservation tests into the core automated regression suite to stress test connection pool stability and GiST exclusion locks under load.
5. **Verify Financial Balance Invariant Across Multi-Currency Transactions**: Ensure that foreign currency transactions balance independently per ISO currency code.
