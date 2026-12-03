# PostgreSQL Verification Matrix & Persistence Integrity Specification

**Document Identifier:** `PSYCHHUB-QA-DELIV-05-PG-MATRIX-v1.0`  
**Classification:** Independent QA Acceptance Specification (Workstream BE-WS14)  
**Author:** Agent G02 / G03 / G05 — Database, Cross-Module Workflow & Security Specialist (Group G)  
**Governing Documents:**
- `docs/specifications/wave1_group_a/shared_contract_catalogue.md`
- `docs/specifications/wave1_group_a/database_integration_architecture_diagram.md`
- `docs/specifications/phase6/group_e/be_ws10_detailed_engineering_specification.md`
- `docs/specifications/phase6/group_e/be_ws11_detailed_engineering_specification.md`
- `docs/specifications/wave1_group_f/06_Safeguarding_Access_and_Escalation_Model.md`
- `database/src/psychhub_db/models/`
- `database/src/psychhub_db/security/` (`apply_rls.py`, `roles.sql`)
- `database/alembic/versions/031e6e8c762e_initial_schema.py`

---

## 1. Executive Summary & The Live PostgreSQL Mandate

PsychHub is a high-assurance, multi-tenant digital mental health and clinical tele-therapy platform operating under the statutory governance of the **Kenya Data Protection Act 2019**, the **KMPDC E-Health Guidelines**, the **GDPR**, and medical ethics standards. The platform's persistence architecture is engineered natively for **PostgreSQL 15+ (target: PostgreSQL 18.x)**, utilizing SQLAlchemy 2.0 and the C-accelerated `psycopg 3` driver.

### 1.1 The Strict PostgreSQL Verification Mandate
> **MANDATORY ACCEPTANCE RULE:**  
> All persistent database tests asserting **Row-Level Security (RLS)**, **Engine GiST Exclusion Constraints**, **Transaction-Local GUC Context**, **PL/pgSQL Procedural Triggers**, **Advisory Locks**, and **Database Role Segregation** **MUST EXECUTE AGAINST A LIVE POSTGRESQL 18 INSTANCE** (e.g., via Dockerized Testcontainers or dedicated PostgreSQL acceptance cluster).  
> **SQLite test execution CANNOT and WILL NOT be accepted as proof of PostgreSQL behavior.** Any test suite that passes against SQLite or utilizes Python-level mock simulations to bypass database engine evaluation is classified as an **INTEGRITY DEFECT (Severity P1)** and immediately fails BE-WS14 acceptance.

### 1.2 Technical Gap Analysis: SQLite vs. PostgreSQL 18 Engine Capabilities

The table below documents the architectural and security divergence between PostgreSQL and SQLite, providing the scientific rationale for the live PostgreSQL testing mandate:

| Database Feature / Invariant | PostgreSQL 18 Engine Behavior | SQLite (In-Memory / File Fallback) | Risk of Relying on SQLite in QA |
|---|---|---|---|
| **Row-Level Security (RLS)** | Kernel-level filtering via `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, and `CREATE POLICY ... AS RESTRICTIVE`. Evaluated per row during plan execution. | **Completely Unsupported.** Does not exist in SQLite engine syntax or architecture. | Clinical records and safeguarding disclosures are exposed across tenant boundaries. Unauthorized role queries return all rows. |
| **GiST Exclusion Constraints** | Mathematical interval collision prevention via `btree_gist` extension (`EXCLUDE USING gist (col WITH =, range WITH &&)`). Raises SQLSTATE `23P01`. | **Completely Unsupported.** SQLite only supports scalar `UNIQUE` and `CHECK`. | Double-booking race conditions pass silently in SQLite, leading to production calendar corruption. |
| **Transaction-Local GUCs** | Session/transaction configuration parameters (`set_config(..., is_local=true)`, `SET LOCAL`, `RESET ALL`). Automatically reverted on `COMMIT`/`ROLLBACK`. | **Completely Unsupported.** SQLite has zero support for session variables or GUCs. | Context isolation and connection pool sanitization tests are invalidated; `SET LOCAL` errors are swallowed. |
| **Procedural PL/pgSQL Triggers** | Full procedural triggers with conditional flow, subqueries, exception raising (`RAISE EXCEPTION`), and `clock_timestamp()` assignment. | **Severely Primitive.** SQLite triggers cannot call PL procedures, query other tables safely, or raise custom SQLSTATE exceptions. | Ledger balancing (`debits = credits`), immutability of posted entries, and recording consent triggers do not fire. |
| **Advisory Locks** | Application-level transaction-scoped distributed synchronization (`pg_advisory_xact_lock(bigint)`). | **Completely Unsupported.** SQLite has no advisory lock primitives. | Financial allocation and subscription renewal concurrency serialization cannot be tested. |
| **Row-Level Locking Semantics** | Granular concurrency controls: `SELECT ... FOR UPDATE`, `FOR NO KEY UPDATE`, `SKIP LOCKED`, `NOWAIT`. | **Completely Unsupported.** SQLite locks the entire database file (table-level or database-level lock). | Concurrent slot reservations and transactional outbox polling cannot be validated under real multi-client load. |
| **Role-Based Privilege Segregation** | Fine-grained RBAC: `db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`, `NOBYPASSRLS`, `REVOKE ... ON TABLE`. | **Completely Unsupported.** SQLite has no concept of database users, roles, grants, or privileges. | Privilege escalation, reporting role data leakage, and migration DDL isolation cannot be verified. |
| **Data Types: TSTZRANGE & NUMERIC** | Native `TSTZRANGE` with microsecond precision and half-open $[)$ interval algebra; exact arbitrary-precision `NUMERIC(12,2)`. | Storage as plain strings, integers, or IEEE 754 floats. Dynamic typing allows float insertion into monetary columns. | Precision loss in financial accounting, rounding anomalies, and interval comparison syntax errors. |

### 1.3 Direct Code Evidence of SQLite Fallback Flaws in Legacy Tests

Inspection of legacy unit tests in `database/tests/` reveals severe technical compromises that masked production bugs:

1. **Exclusion Constraint Bypass** (`database/tests/concurrency/test_booking_slot_exclusion.py:94-113`):
   ```python
   # Legacy flawed test
   is_postgresql = db_session.bind.dialect.name == "postgresql"
   if is_postgresql:
       # Checks PostgreSQL GiST exclusion constraint (23P01)
       ...
   else:
       # SQLite fallback: Python mathematical interval check
       overlap = (start2 < end1) and (end2 > start1)
       assert overlap, "Slots must overlap mathematically"
   ```
   *Flaw*: The SQLite branch tests Python math (`<` and `>`), NOT the persistence engine. It completely fails to verify whether two concurrent transactions can simultaneously commit overlapping reservations.

2. **Ledger Immutability Bypass** (`database/tests/finance/test_ledger_balancing.py:164-178`):
   ```python
   # Legacy flawed test
   if is_postgresql:
       with pytest.raises(Exception, match="immutable"):
           e1.amount = Decimal("2000.00")
           db_session.flush()
   else:
       # SQLite fallback: Application manually reverts mutation in Python!
       assert txn.is_posted is True
       e1.amount = Decimal("1000.00")
       db_session.flush()
   ```
   *Flaw*: Because SQLite lacks the trigger, the test manually reverts the mutation in Python rather than verifying engine rejection.

3. **RLS Simulation Fallback** (`database/tests/security/test_rls_isolation.py:76-86`):
   ```python
   # Legacy flawed test
   is_authorized = (
       current_role in ("safeguarding_lead", "safeguarding_officer")
       or sess.execute(select(SafeguardingAssignment)...).scalar_one_or_none() is not None
   )
   assert not is_authorized
   ```
   *Flaw*: The test does NOT execute `SELECT * FROM safeguarding_cases` under PostgreSQL role `db_app`. Instead, it evaluates a Python boolean expression. Any syntax error or security hole in the actual SQL RLS policy passes undetected.

---

## 2. Exhaustive Database Verification Matrix: 58 Entities Across 10 Modules

Every table inherits from `psychhub_db.core.base.Base` with standardized naming conventions (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`). All Primary Keys use RFC 4122 UUID v4 (`UUIDPrimaryKeyMixin` or explicit UUID column) with client-side default and server-side `gen_random_uuid()`. Timestamps are normalized to UTC `TIMESTAMPTZ` (`DateTime(timezone=True)`).

The matrix below establishes the complete verification baseline for all 58 declarative entities:

### 2.1 Module 1: Finance (`psychhub_db.models.finance`) — 6 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `LedgerAccount` | `ledger_accounts` | UUID | `account_code` (VARCHAR 64), `account_name` (VARCHAR 128), `account_type` (VARCHAR 32), `normal_balance` (VARCHAR 16), `currency` (VARCHAR 3), `parent_account_id` (UUID), `is_active` (BOOL) | `ck_ledger_account_type`: `account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`<br>`ck_ledger_normal_balance`: `normal_balance IN ('debit', 'credit')`<br>`uq_ledger_accounts_account_code` | `parent_account_id -> ledger_accounts.id` (RESTRICT) | Read-only in `db_reporting` | `test_ledger_account_constraints()` |
| `LedgerTransaction` | `ledger_transactions` | UUID | `transaction_reference` (VARCHAR 64), `transaction_type` (VARCHAR 32), `description` (TEXT), `source_document_type` (VARCHAR 64), `source_document_id` (UUID), `is_posted` (BOOL), `posted_at` (TIMESTAMPTZ), `voided_at` (TIMESTAMPTZ), `voided_by_transaction_id` (UUID) | `ck_ledger_txn_type`: `transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')`<br>`uq_ledger_transactions_transaction_reference`<br>`ix_ledger_txn_posted` | `voided_by_transaction_id -> ledger_transactions.id` (RESTRICT) | Triggers: `trg_ledger_transaction_balance`, `trg_ledger_entry_immutable` | `test_ledger_transaction_posting_balance()` |
| `LedgerEntry` | `ledger_entries` | UUID | `transaction_id` (UUID), `account_id` (UUID), `entry_type` (VARCHAR 16), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `description` (TEXT), `sequence_order` (INT) | `ck_entry_positive_amount`: `amount > 0`<br>`ck_entry_type`: `entry_type IN ('debit', 'credit')`<br>`ix_ledger_entry_transaction`<br>`ix_ledger_entry_account` | `transaction_id -> ledger_transactions.id` (RESTRICT)<br>`account_id -> ledger_accounts.id` (RESTRICT) | Trigger: `trg_ledger_entry_immutable` (rejects UPDATE/DELETE on posted) | `test_ledger_entry_immutability_enforcement()` |
| `Payout` | `payouts` | UUID | `payout_reference` (VARCHAR 64), `professional_profile_id` (UUID), `total_amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `payout_provider` (VARCHAR 32), `provider_payout_reference` (VARCHAR 128), `status` (VARCHAR 32), `failure_reason` (TEXT), `initiated_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_payout_minimum_amount`: `total_amount >= 1000.00`<br>`ck_payout_status`: `status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')`<br>`uq_payouts_payout_reference`<br>`ix_payouts_profile_status` | `professional_profile_id -> professional_profiles.id` (RESTRICT) | Standard DML under `db_app` | `test_payout_minimum_threshold()` |
| `PayoutItem` | `payout_items` | UUID | `payout_id` (UUID), `earning_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3) | `ck_payout_item_positive_amount`: `amount > 0`<br>`uq_payout_items_earning_id` | `payout_id -> payouts.id` (CASCADE)<br>`earning_id -> professional_earnings.id` (RESTRICT) | Standard DML under `db_app` | `test_payout_item_uniqueness()` |
| `ReconciliationRecord` | `reconciliation_records` | UUID | `reconciliation_reference` (VARCHAR 64), `reconciliation_type` (VARCHAR 32), `period_start` (TIMESTAMPTZ), `period_end` (TIMESTAMPTZ), `currency` (VARCHAR 3), `expected_total` (NUMERIC 12,2), `actual_total` (NUMERIC 12,2), `discrepancy` (NUMERIC 12,2), `status` (VARCHAR 32), `performed_by_user_id` (UUID) | `ck_recon_period_order`: `period_end > period_start`<br>`ck_recon_status`: `status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')`<br>`uq_reconciliation_records_reference` | `performed_by_user_id -> users.id` (RESTRICT) | Standard DML under `db_app` | `test_reconciliation_period_check()` |

### 2.2 Module 2: Bookings & Sessions (`psychhub_db.models.bookings`) — 7 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `SlotReservation` | `slot_reservations` | UUID | `professional_profile_id` (UUID), `client_user_id` (UUID), `service_id` (UUID), `start_time` (TIMESTAMPTZ), `end_time` (TIMESTAMPTZ), `status` (VARCHAR 32), `expires_at` (TIMESTAMPTZ) | `ck_slot_res_duration`: `end_time > start_time`<br>`ck_slot_res_status`: `status IN ('reserved', 'confirmed', 'released', 'expired')`<br>**Engine GiST Exclusion Constraint**: `ex_slot_reservations_no_overlap` | `professional_profile_id -> professional_profiles.id`<br>`client_user_id -> users.id`<br>`service_id -> professional_services.id` | **GiST temporal exclusion constraint** | `test_slot_reservation_gist_exclusion()` |
| `Booking` | `bookings` | UUID | `booking_reference` (VARCHAR 32), `client_user_id` (UUID), `professional_profile_id` (UUID), `service_id` (UUID), `slot_reservation_id` (UUID), `start_time` (TIMESTAMPTZ), `end_time` (TIMESTAMPTZ), `price_snapshot` (NUMERIC 12,2), `currency_snapshot` (VARCHAR 3), `booking_type` (VARCHAR 32), `status` (VARCHAR 32), `cancellation_reason` (TEXT) | `uq_bookings_booking_reference`<br>`uq_bookings_slot_reservation_id`<br>`ck_booking_price_positive`: `price_snapshot >= 0` | `client_user_id -> users.id`<br>`professional_profile_id -> professional_profiles.id`<br>`service_id -> professional_services.id`<br>`slot_reservation_id -> slot_reservations.id` | Standard DML under `db_app` | `test_booking_creation_immutability()` |
| `SessionModel` | `sessions` | UUID | `booking_id` (UUID), `professional_user_id` (UUID), `client_user_id` (UUID), `session_status` (VARCHAR 32), `actual_start` (TIMESTAMPTZ), `actual_end` (TIMESTAMPTZ) | `uq_sessions_booking_id`<br>`ck_session_status`: `session_status IN ('scheduled', 'started', 'completed', 'cancelled', 'no_show')` | `booking_id -> bookings.id`<br>`professional_user_id -> users.id`<br>`client_user_id -> users.id` | Standard DML under `db_app` | `test_session_lifecycle_transitions()` |
| `VideoMeeting` | `video_meetings` | UUID | `session_id` (UUID), `room_name` (VARCHAR 255), `meeting_provider` (VARCHAR 32), `meeting_status` (VARCHAR 32), `started_at` (TIMESTAMPTZ), `ended_at` (TIMESTAMPTZ) | `uq_video_meetings_room_name`<br>`ck_video_meeting_status`: `meeting_status IN ('pending', 'active', 'ended', 'failed')` | `session_id -> sessions.id` (CASCADE) | Standard DML under `db_app` | `test_video_meeting_uniqueness()` |
| `MeetingParticipant` | `meeting_participants` | UUID | `video_meeting_id` (UUID), `user_id` (UUID), `participant_role` (VARCHAR 32), `joined_at` (TIMESTAMPTZ), `left_at` (TIMESTAMPTZ) | `ck_participant_role`: `participant_role IN ('moderator', 'participant', 'observer')`<br>`ix_meeting_participants_meeting` | `video_meeting_id -> video_meetings.id` (CASCADE)<br>`user_id -> users.id` | Standard DML under `db_app` | `test_meeting_participant_roles()` |
| `RecordingConsent` | `recording_consents` | UUID | `session_id` (UUID), `video_meeting_id` (UUID), `user_id` (UUID), `consent_record_id` (UUID), `decision` (VARCHAR 16), `captured_at` (TIMESTAMPTZ) | `ck_recording_consent_decision`: `decision IN ('granted', 'denied', 'revoked')`<br>`uq_rec_consent_session_user` (`session_id`, `user_id`) | `session_id -> sessions.id` (CASCADE)<br>`video_meeting_id -> video_meetings.id`<br>`user_id -> users.id`<br>`consent_record_id -> consent_records.id` | Trigger requirement for recordings | `test_recording_consent_uniqueness()` |
| `RecordingMetadata` | `recordings` | UUID | `session_id` (UUID), `recording_consent_id` (UUID), `storage_ref` (VARCHAR 512), `file_size_bytes` (INT), `duration_seconds` (INT), `mime_type` (VARCHAR 100), `sha256_checksum` (VARCHAR 64), `recording_status` (VARCHAR 32) | `ck_recording_file_size`: `file_size_bytes > 0`<br>`ck_recording_status`: `recording_status IN ('processing', 'stored', 'failed', 'deleted')` | `session_id -> sessions.id` (CASCADE)<br>`recording_consent_id -> recording_consents.id` | **Trigger**: `trg_check_recording_consent` | `test_recording_metadata_consent_trigger()` |

### 2.3 Module 3: Identity & Access (`psychhub_db.models.identity`) — 8 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `User` | `users` | UUID | `email` (VARCHAR 255), `password_hash` (VARCHAR 255), `account_status` (VARCHAR 32), `email_verified` (BOOL), `phone_number` (VARCHAR 32), `phone_verified` (BOOL), `failed_login_attempts` (INT), `locked_until` (TIMESTAMPTZ) | `ck_user_status`: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`<br>`ix_users_lower_email`: `lower(email)` UNIQUE | None | Zero plain password storage | `test_user_email_case_insensitivity()` |
| `UserProfile` | `user_profiles` | UUID | `user_id` (UUID), `first_name` (VARCHAR 100), `last_name` (VARCHAR 100), `display_name` (VARCHAR 100), `date_of_birth` (DATE), `age_bracket` (VARCHAR 16), `timezone` (VARCHAR 64), `locale` (VARCHAR 10), `bio` (TEXT) | `uq_user_profiles_user_id`<br>`ck_user_profiles_age_bracket`: `age_bracket IN ('adult', 'minor', 'senior')` | `user_id -> users.id` (CASCADE) | Standard DML under `db_app` | `test_user_profile_one_to_one()` |
| `Role` | `roles` | UUID | `name` (VARCHAR 64), `description` (TEXT), `is_system_role` (BOOL) | `uq_roles_name` | None | Read-only in `db_reporting` | `test_role_name_uniqueness()` |
| `UserRole` | `user_roles` | UUID | `user_id` (UUID), `role_id` (UUID), `assigned_at` (TIMESTAMPTZ), `assigned_by_user_id` (UUID) | `uq_user_roles_user_role` (`user_id`, `role_id`) | `user_id -> users.id` (CASCADE)<br>`role_id -> roles.id` (CASCADE) | Standard DML under `db_app` | `test_user_role_assignment_uniqueness()` |
| `AuthSession` | `auth_sessions` | UUID | `user_id` (UUID), `session_token_hash` (VARCHAR 255), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `expires_at` (TIMESTAMPTZ), `is_revoked` (BOOL), `revoked_at` (TIMESTAMPTZ), `revocation_reason` (VARCHAR 128) | `uq_auth_sessions_session_token_hash`<br>`ix_auth_sessions_user_active` | `user_id -> users.id` (CASCADE) | Revoked from `db_reporting` | `test_auth_session_revocation()` |
| `EmailVerification` | `email_verifications` | UUID | `user_id` (UUID), `email` (VARCHAR 255), `token_hash` (VARCHAR 255), `expires_at` (TIMESTAMPTZ), `is_used` (BOOL), `used_at` (TIMESTAMPTZ) | `uq_email_verifications_token_hash` | `user_id -> users.id` (CASCADE) | Revoked from `db_reporting` | `test_email_verification_lifecycle()` |
| `AccountStatusHistory` | `account_status_history` | UUID | `user_id` (UUID), `old_status` (VARCHAR 32), `new_status` (VARCHAR 32), `reason` (TEXT), `changed_by_user_id` (UUID), `changed_at` (TIMESTAMPTZ) | `ix_account_status_history_user` | `user_id -> users.id` (CASCADE) | Append-only audit | `test_account_status_history_audit()` |
| `SecurityEvent` | `security_events` | UUID | `user_id` (UUID), `event_type` (VARCHAR 64), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `details` (TEXT), `occurred_at` (TIMESTAMPTZ) | `ix_security_events_user`<br>`ix_security_events_occurred_at` | `user_id -> users.id` (SET NULL) | Revoked from `db_reporting` | `test_security_event_logging()` |

### 2.4 Module 4: Therapist-Client Engagements & Intake (`psychhub_db.models.engagements`) — 8 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `ClientProfessionalRelationship` | `client_professional_relationships` | UUID | `client_user_id` (UUID), `professional_profile_id` (UUID), `status` (VARCHAR 32), `established_at` (TIMESTAMPTZ), `terminated_at` (TIMESTAMPTZ) | `ck_rel_status`: `status IN ('active', 'paused', 'terminated')`<br>`uq_client_pro_rel` (`client_user_id`, `professional_profile_id`) | `client_user_id -> users.id`<br>`professional_profile_id -> professional_profiles.id` | Relationship foundation | `test_client_professional_relationship_uniqueness()` |
| `IntakeForm` | `intake_forms` | UUID | `professional_profile_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `version` (INT), `is_active` (BOOL) | `uq_intake_forms_profile_version` (`professional_profile_id`, `version`) | `professional_profile_id -> professional_profiles.id` | Standard DML under `db_app` | `test_intake_form_versioning()` |
| `IntakeQuestion` | `intake_questions` | UUID | `intake_form_id` (UUID), `question_key` (VARCHAR 64), `question_text` (TEXT), `question_type` (VARCHAR 32), `options` (TEXT), `is_required` (BOOL), `display_order` (INT) | `ck_question_type`: `question_type IN ('text', 'multiple_choice', 'rating_scale', 'boolean')`<br>`uq_intake_question_order` (`intake_form_id`, `display_order`) | `intake_form_id -> intake_forms.id` (CASCADE) | Standard DML under `db_app` | `test_intake_question_ordering()` |
| `IntakeSubmission` | `intake_submissions` | UUID | `intake_form_id` (UUID), `client_user_id` (UUID), `relationship_id` (UUID), `submission_status` (VARCHAR 32), `submitted_at` (TIMESTAMPTZ), `reviewed_at` (TIMESTAMPTZ), `reviewed_by_user_id` (UUID) | `ck_intake_sub_status`: `submission_status IN ('draft', 'submitted', 'reviewed')`<br>`ix_intake_sub_client_form` | `intake_form_id -> intake_forms.id`<br>`client_user_id -> users.id`<br>`relationship_id -> client_professional_relationships.id`<br>`reviewed_by_user_id -> users.id` | Revoked from `db_reporting` | `test_intake_submission_lifecycle()` |
| `IntakeResponse` | `intake_responses` | UUID | `submission_id` (UUID), `question_id` (UUID), `response_value` (TEXT) | `uq_intake_resp_sub_q` (`submission_id`, `question_id`) | `submission_id -> intake_submissions.id` (CASCADE)<br>`question_id -> intake_questions.id` | **RLS Enforced**: `p_intake_responses_access` (RESTRICTIVE) | `test_intake_response_rls_isolation()` |
| `ConsentType` | `consent_types` | UUID | `code` (VARCHAR 64), `name` (VARCHAR 128), `description` (TEXT), `is_mandatory` (BOOL) | `uq_consent_types_code` | None | Standard DML under `db_app` | `test_consent_type_uniqueness()` |
| `ConsentVersion` | `consent_versions` | UUID | `consent_type_id` (UUID), `version_number` (VARCHAR 32), `title` (VARCHAR 255), `content_text` (TEXT), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `is_published` (BOOL) | `uq_consent_version_type_num` (`consent_type_id`, `version_number`) | `consent_type_id -> consent_types.id` | Standard DML under `db_app` | `test_consent_versioning()` |
| `ConsentRecord` | `consent_records` | UUID | `user_id` (UUID), `consent_version_id` (UUID), `status` (VARCHAR 32), `granted_at` (TIMESTAMPTZ), `withdrawn_at` (TIMESTAMPTZ), `ip_address` (VARCHAR 45), `user_agent` (TEXT) | `ck_consent_record_status`: `status IN ('granted', 'withdrawn')` | `user_id -> users.id`<br>`consent_version_id -> consent_versions.id` | **RLS Enforced**: `p_consent_records_access` (RESTRICTIVE) | `test_consent_record_rls_isolation()` |

### 2.5 Module 5: Marketplace & Educational Programmes (`psychhub_db.models.marketplace`) — 8 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `Programme` | `programmes` | UUID | `creator_profile_id` (UUID), `slug` (VARCHAR 255), `title` (VARCHAR 255), `summary` (TEXT), `description` (TEXT), `pricing_type` (VARCHAR 16), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `difficulty_level` (VARCHAR 32), `publication_status` (VARCHAR 32), `published_at` (TIMESTAMPTZ) | `ck_programme_price_positive`: `price >= 0`<br>`ck_programme_pricing_type`: `pricing_type IN ('free', 'paid')`<br>`ck_programme_pub_status`: `publication_status IN ('draft', 'published', 'archived', 'suspended')`<br>`uq_programmes_slug` | `creator_profile_id -> professional_profiles.id` | Standard DML under `db_app` | `test_programme_pricing_constraints()` |
| `Module` | `modules` | UUID | `programme_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `display_order` (INT), `is_published` (BOOL) | `uq_module_programme_order` (`programme_id`, `display_order`) | `programme_id -> programmes.id` (CASCADE) | Standard DML under `db_app` | `test_module_display_ordering()` |
| `Lesson` | `lessons` | UUID | `module_id` (UUID), `title` (VARCHAR 255), `slug` (VARCHAR 255), `content_type` (VARCHAR 32), `body_content` (TEXT), `media_storage_ref` (VARCHAR 512), `duration_seconds` (INT), `display_order` (INT), `is_preview` (BOOL), `is_published` (BOOL) | `uq_lesson_module_order` (`module_id`, `display_order`)<br>`ck_lesson_duration`: `duration_seconds >= 0` | `module_id -> modules.id` (CASCADE) | Standard DML under `db_app` | `test_lesson_module_ordering()` |
| `Resource` | `resources` | UUID | `title` (VARCHAR 255), `description` (TEXT), `resource_type` (VARCHAR 32), `storage_ref` (VARCHAR 512), `file_size_bytes` (INT), `mime_type` (VARCHAR 100) | `ck_resource_size`: `file_size_bytes > 0` | None | Zero binary in DB | `test_resource_storage_ref()` |
| `ResourceAttachment` | `resource_attachments` | UUID | `resource_id` (UUID), `programme_id` (UUID), `attachable_type` (VARCHAR 32), `attachable_id` (UUID), `display_order` (INT) | `ck_attachable_type`: `attachable_type IN ('programme', 'module', 'lesson')` | `resource_id -> resources.id` (CASCADE)<br>`programme_id -> programmes.id` (CASCADE) | Standard DML under `db_app` | `test_resource_attachment_linkage()` |
| `PriceHistory` | `price_history` | UUID | `programme_id` (UUID), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `changed_by_user_id` (UUID) | `ck_price_history_positive`: `price >= 0` | `programme_id -> programmes.id` (CASCADE)<br>`changed_by_user_id -> users.id` | Append-only audit | `test_price_history_tracking()` |
| `PublicationHistory` | `publication_history` | UUID | `programme_id` (UUID), `old_status` (VARCHAR 32), `new_status` (VARCHAR 32), `reason` (TEXT), `changed_by_user_id` (UUID), `changed_at` (TIMESTAMPTZ) | None | `programme_id -> programmes.id` (CASCADE)<br>`changed_by_user_id -> users.id` | Append-only audit | `test_publication_history_audit()` |
| `Enrolment` | `enrolments` | UUID | `user_id` (UUID), `programme_id` (UUID), `enrolment_type` (VARCHAR 16), `payment_allocation_id` (UUID), `status` (VARCHAR 32), `enrolled_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_enrolment_type`: `enrolment_type IN ('free', 'paid', 'promotional')`<br>`ck_enrolment_status`: `status IN ('active', 'completed', 'revoked', 'expired')`<br>`uq_enrolments_user_programme` (`user_id`, `programme_id`) | `user_id -> users.id` (CASCADE)<br>`programme_id -> programmes.id` (CASCADE)<br>`payment_allocation_id -> payment_allocations.id` (SET NULL) | Standard DML under `db_app` | `test_enrolment_repeat_prevention()` |

### 2.6 Module 6: Learning Progress (`psychhub_db.models.learning`) — 3 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `ProgrammeProgress` | `programme_progress` | UUID | `enrolment_id` (UUID), `completed_lessons_count` (INT), `total_lessons_count` (INT), `progress_percentage` (NUMERIC 5,2), `is_completed` (BOOL), `last_accessed_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_prog_progress_pct`: `progress_percentage >= 0.00 AND progress_percentage <= 100.00`<br>`uq_programme_progress_enrolment_id` | `enrolment_id -> enrolments.id` (CASCADE) | Standard DML under `db_app` | `test_programme_progress_percentage_bound()` |
| `ModuleProgress` | `module_progress` | UUID | `enrolment_id` (UUID), `module_id` (UUID), `completed_lessons_count` (INT), `total_lessons_count` (INT), `is_completed` (BOOL), `completed_at` (TIMESTAMPTZ) | `uq_module_progress_enrolment` (`enrolment_id`, `module_id`) | `enrolment_id -> enrolments.id` (CASCADE)<br>`module_id -> modules.id` (CASCADE) | Standard DML under `db_app` | `test_module_progress_uniqueness()` |
| `LessonProgress` | `lesson_progress` | UUID | `enrolment_id` (UUID), `lesson_id` (UUID), `status` (VARCHAR 32), `progress_seconds` (INT), `completed_at` (TIMESTAMPTZ), `last_accessed_at` (TIMESTAMPTZ) | `ck_lesson_progress_status`: `status IN ('not_started', 'in_progress', 'completed')`<br>`uq_lesson_progress_enrolment` (`enrolment_id`, `lesson_id`) | `enrolment_id -> enrolments.id` (CASCADE)<br>`lesson_id -> lessons.id` (CASCADE) | Standard DML under `db_app` | `test_lesson_progress_status_enum()` |

### 2.7 Module 7: Administration & Safeguarding (`psychhub_db.models.administration`) — 10 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `SafeguardingCase` | `safeguarding_cases` | UUID | `case_reference` (VARCHAR 32), `affected_user_id` (UUID), `reporter_user_id` (UUID), `risk_level` (VARCHAR 32), `incident_category` (VARCHAR 64), `summary` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `opened_at` (TIMESTAMPTZ), `closed_at` (TIMESTAMPTZ) | `ck_sg_risk_level`: `risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')`<br>`ck_sg_status`: `status IN ('opened', 'under_investigation', 'escalated', 'resolved', 'closed')`<br>`uq_sg_cases_ref`<br>`ix_sg_cases_status`<br>`ix_sg_cases_affected_user` | `affected_user_id -> users.id`<br>`reporter_user_id -> users.id` | **RLS Enforced**: `p_safeguarding_cases_access` (RESTRICTIVE, `FORCE RLS`). Blocked from `db_reporting`. | `test_safeguarding_case_rls_isolation()` |
| `SafeguardingAssignment` | `safeguarding_assignments` | UUID | `case_id` (UUID), `officer_user_id` (UUID), `assigned_by_user_id` (UUID), `role_in_case` (VARCHAR 32), `is_active` (BOOL), `assigned_at` (TIMESTAMPTZ) | `uq_sg_assign_case_officer` (`case_id`, `officer_user_id`) | `case_id -> safeguarding_cases.id` (CASCADE)<br>`officer_user_id -> users.id`<br>`assigned_by_user_id -> users.id` | Core lookup in RLS policies. Blocked from `db_reporting` (DISC-01 fix). | `test_safeguarding_assignment_uniqueness()` |
| `SafeguardingEvidence` | `safeguarding_evidence` | UUID | `case_id` (UUID), `storage_ref` (VARCHAR 512), `description` (TEXT), `mime_type` (VARCHAR 100), `file_size_bytes` (INT), `sha256_checksum` (VARCHAR 64), `uploaded_by_user_id` (UUID), `uploaded_at` (TIMESTAMPTZ) | `ck_sg_evidence_size`: `file_size_bytes > 0` | `case_id -> safeguarding_cases.id` (CASCADE)<br>`uploaded_by_user_id -> users.id` | **RLS Enforced**: `p_safeguarding_evidence_access` (RESTRICTIVE, `FORCE RLS`). Blocked from `db_reporting` (DISC-01 fix). | `test_safeguarding_evidence_rls_isolation()` |
| `SafeguardingEvent` | `safeguarding_events` | UUID | `case_id` (UUID), `event_type` (VARCHAR 64), `actor_user_id` (UUID), `details` (TEXT), `occurred_at` (TIMESTAMPTZ) | `ix_safeguarding_events_case` | `case_id -> safeguarding_cases.id` (CASCADE)<br>`actor_user_id -> users.id` | Append-only audit. Blocked from `db_reporting`. | `test_safeguarding_event_audit()` |
| `SupportTicket` | `support_tickets` | UUID | `ticket_reference` (VARCHAR 32), `reporter_user_id` (UUID), `category` (VARCHAR 64), `priority` (VARCHAR 16), `subject` (VARCHAR 256), `description` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `resolved_at` (TIMESTAMPTZ) | `ck_ticket_priority`: `priority IN ('low', 'medium', 'high', 'urgent')`<br>`ck_ticket_status`: `status IN ('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`<br>`uq_support_tickets_ref`<br>`ix_tickets_reporter_status` | `reporter_user_id -> users.id` | Standard DML under `db_app` | `test_support_ticket_lifecycle()` |
| `TicketMessage` | `ticket_messages` | UUID | `ticket_id` (UUID), `sender_user_id` (UUID), `message_body` (TEXT), `is_internal_note` (BOOL), `created_at` (TIMESTAMPTZ) | `ix_ticket_messages_ticket` | `ticket_id -> support_tickets.id` (CASCADE)<br>`sender_user_id -> users.id` | Standard DML under `db_app` | `test_ticket_message_internal_note_isolation()` |
| `Complaint` | `complaints` | UUID | `complaint_reference` (VARCHAR 32), `complainant_user_id` (UUID), `respondent_user_id` (UUID), `complaint_category` (VARCHAR 64), `description` (TEXT), `status` (VARCHAR 32), `resolution_notes` (TEXT), `resolved_at` (TIMESTAMPTZ) | `ck_complaint_status`: `status IN ('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')`<br>`uq_complaints_ref`<br>`ix_complaints_respondent` | `complainant_user_id -> users.id`<br>`respondent_user_id -> users.id` | Standard DML under `db_app` | `test_complaint_status_machine()` |
| `ModerationCase` | `moderation_cases` | UUID | `case_reference` (VARCHAR 32), `content_type` (VARCHAR 32), `content_id` (UUID), `reason` (TEXT), `reported_by_user_id` (UUID), `status` (VARCHAR 32) | `ck_mod_content_type`: `content_type IN ('programme', 'lesson', 'resource', 'profile')`<br>`ck_mod_status`: `status IN ('pending_review', 'under_review', 'approved', 'rejected', 'removed')`<br>`uq_moderation_cases_ref`<br>`ix_mod_cases_content` | `reported_by_user_id -> users.id` | Standard DML under `db_app` | `test_moderation_case_content_types()` |
| `Notification` | `notifications` | UUID | `user_id` (UUID), `template_id` (UUID), `notification_type` (VARCHAR 64), `title` (VARCHAR 256), `body` (TEXT), `action_url` (VARCHAR 512), `is_read` (BOOL), `read_at` (TIMESTAMPTZ) | `ix_notifications_user_read`<br>`ix_notifications_user_created` | `user_id -> users.id` (CASCADE)<br>`template_id -> notification_templates.id` | Standard DML under `db_app` | `test_notification_read_tracking()` |
| `AdministrativeAction` | `administrative_actions` | UUID | `admin_user_id` (UUID), `action_type` (VARCHAR 64), `target_type` (VARCHAR 64), `target_id` (VARCHAR 128), `description` (TEXT), `metadata_json` (TEXT), `performed_at` (TIMESTAMPTZ) | `ix_admin_actions_admin`<br>`ix_admin_actions_target` | `admin_user_id -> users.id` | Append-only audit | `test_administrative_action_audit_record()` |

### 2.8 Module 8: Audit, Privacy & Governance (`psychhub_db.models.audit`) — 8 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `AuditEvent` | `audit_events` | UUID | `event_type` (VARCHAR 64), `actor_user_id` (UUID), `actor_role` (VARCHAR 64), `action` (VARCHAR 64), `resource_type` (VARCHAR 64), `resource_id` (VARCHAR 128), `outcome` (VARCHAR 16), `correlation_id` (UUID), `ip_address` (VARCHAR 45), `user_agent` (TEXT), `metadata_json` (TEXT) | `ck_audit_outcome`: `outcome IN ('success', 'failure', 'denied', 'error')`<br>`ix_audit_events_actor`<br>`ix_audit_events_resource`<br>`ix_audit_events_correlation` | `actor_user_id -> users.id` (SET NULL) | Append-only. SHA-256 cryptographic chain in `metadata_json`. | `test_audit_event_hash_chain_verification()` |
| `SensitiveAccessEvent` | `sensitive_access_events` | UUID | `accessor_user_id` (UUID), `accessor_role` (VARCHAR 64), `target_data_domain` (VARCHAR 32), `target_record_id` (UUID), `access_reason` (TEXT), `action_type` (VARCHAR 32), `ip_address` (VARCHAR 45), `accessed_at` (TIMESTAMPTZ) | `ck_sensitive_data_domain`: `target_data_domain IN ('safeguarding', 'intake', 'recording', 'credential_document')`<br>`ck_sensitive_action_type`: `action_type IN ('read', 'download', 'export', 'delete')`<br>`ix_sensitive_access_target` | `accessor_user_id -> users.id` | Append-only synchronous audit | `test_sensitive_access_event_domains()` |
| `PrivacyNoticeVersion` | `privacy_notice_versions` | UUID | `version_label` (VARCHAR 32), `content` (TEXT), `effective_date` (TIMESTAMPTZ), `is_active` (BOOL) | `uq_privacy_notice_label` | None | Active version gate | `test_privacy_notice_uniqueness()` |
| `PrivacyAcknowledgement` | `privacy_acknowledgements` | UUID | `user_id` (UUID), `notice_version_id` (UUID), `acknowledged_at` (TIMESTAMPTZ), `ip_address` (VARCHAR 45) | `uq_privacy_ack_user_version` (`user_id`, `notice_version_id`) | `user_id -> users.id` (CASCADE)<br>`notice_version_id -> privacy_notice_versions.id` | Gate requirement | `test_privacy_acknowledgement_uniqueness()` |
| `DataRetentionHold` | `data_retention_holds` | UUID | `hold_reference` (VARCHAR 32), `hold_type` (VARCHAR 32), `target_entity_type` (VARCHAR 64), `target_entity_id` (UUID), `reason` (TEXT), `placed_by_user_id` (UUID), `placed_at` (TIMESTAMPTZ), `released_by_user_id` (UUID), `released_at` (TIMESTAMPTZ), `is_active` (BOOL) | `ck_hold_type`: `hold_type IN ('legal_hold', 'safeguarding_hold', 'regulatory_hold')`<br>`uq_retention_holds_ref`<br>`ix_retention_holds_target`<br>`ix_retention_holds_active` | `placed_by_user_id -> users.id`<br>`released_by_user_id -> users.id` | Blocks DSR erasure | `test_data_retention_hold_blocks_erasure()` |
| `DataSubjectRequest` | `data_subject_requests` | UUID | `request_reference` (VARCHAR 32), `user_id` (UUID), `request_type` (VARCHAR 32), `status` (VARCHAR 32), `rejection_reason` (TEXT), `deadline_date` (DATE), `requested_at` (TIMESTAMPTZ), `completed_at` (TIMESTAMPTZ) | `ck_dsr_type`: `request_type IN ('access', 'erasure', 'rectification', 'restriction', 'portability')`<br>`ck_dsr_status`: `status IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')`<br>`uq_dsr_ref`<br>`ix_dsr_user_status` | `user_id -> users.id` | 30-day statutory SLA | `test_dsr_status_transitions()` |
| `DataSubjectRequestEvent` | `data_subject_request_events` | UUID | `request_id` (UUID), `actor_user_id` (UUID), `event_type` (VARCHAR 64), `notes` (TEXT), `occurred_at` (TIMESTAMPTZ) | `ix_dsr_events_request` | `request_id -> data_subject_requests.id` (CASCADE)<br>`actor_user_id -> users.id` | Append-only audit | `test_dsr_event_logging()` |
| `DataLifecycleEvent` | `data_lifecycle_events` | UUID | `entity_type` (VARCHAR 64), `entity_id` (UUID), `lifecycle_action` (VARCHAR 32), `policy_rule` (VARCHAR 64), `executed_by` (VARCHAR 64), `occurred_at` (TIMESTAMPTZ) | `ck_lifecycle_action`: `lifecycle_action IN ('archived', 'anonymized', 'purged', 'retention_extended')`<br>`ix_lifecycle_entity` | None | Append-only audit | `test_data_lifecycle_event_logging()` |

### 2.9 Module 9: Payments, Subscriptions & Earnings (`psychhub_db.models.payments`) — 9 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `PaymentProvider` | `payment_providers` | UUID | `code` (VARCHAR 32), `name` (VARCHAR 128), `provider_type` (VARCHAR 32), `configuration_ref` (VARCHAR 256), `is_active` (BOOL) | `ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`<br>`uq_payment_providers_code` | None | Standard DML under `db_app` | `test_payment_provider_code_uniqueness()` |
| `Payment` | `payments` | UUID | `payment_reference` (VARCHAR 64), `provider_id` (UUID), `payer_user_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `payment_purpose` (VARCHAR 32), `status` (VARCHAR 32), `failure_reason` (TEXT) | `ck_payment_positive_amount`: `amount > 0`<br>`ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`<br>`ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`<br>`uq_payments_ref`<br>`ix_payments_payer_status` | `provider_id -> payment_providers.id`<br>`payer_user_id -> users.id` | Standard DML under `db_app` | `test_payment_positive_amount()` |
| `ProviderEvent` | `provider_events` | UUID | `provider_id` (UUID), `event_id` (VARCHAR 128), `idempotency_key` (VARCHAR 128), `event_type` (VARCHAR 64), `payload` (TEXT), `processing_status` (VARCHAR 32), `error_details` (TEXT), `processed_at` (TIMESTAMPTZ) | `ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`<br>`uq_provider_events_idempotency_key`<br>`ix_provider_events_provider_type` | `provider_id -> payment_providers.id` | Tier 1 idempotency | `test_provider_event_idempotency_rejection()` |
| `FinancialObligation` | `financial_obligations` | UUID | `debtor_user_id` (UUID), `obligation_type` (VARCHAR 32), `target_type` (VARCHAR 32), `target_id` (UUID), `amount_due` (NUMERIC 12,2), `amount_paid` (NUMERIC 12,2), `currency` (VARCHAR 3), `status` (VARCHAR 32), `due_date` (TIMESTAMPTZ) | `ck_obligation_positive_amount`: `amount_due > 0`<br>`ck_obligation_paid_non_negative`: `amount_paid >= 0`<br>`ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`<br>`ix_obligations_debtor_status` | `debtor_user_id -> users.id` | Standard DML under `db_app` | `test_financial_obligation_amounts()` |
| `PaymentAllocation` | `payment_allocations` | UUID | `payment_id` (UUID), `obligation_id` (UUID), `allocated_amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `allocated_at` (TIMESTAMPTZ) | `ck_alloc_positive_amount`: `allocated_amount > 0`<br>`ix_allocations_payment`<br>`ix_allocations_obligation` | `payment_id -> payments.id`<br>`obligation_id -> financial_obligations.id` | Standard DML under `db_app` | `test_payment_allocation_positive()` |
| `Refund` | `refunds` | UUID | `refund_reference` (VARCHAR 64), `payment_id` (UUID), `payment_allocation_id` (UUID), `amount` (NUMERIC 12,2), `currency` (VARCHAR 3), `refund_type` (VARCHAR 16), `status` (VARCHAR 32), `reason` (TEXT), `requested_by_user_id` (UUID), `approved_by_user_id` (UUID), `provider_refund_reference` (VARCHAR 128), `processed_at` (TIMESTAMPTZ) | `ck_refund_positive_amount`: `amount > 0`<br>`ck_refund_type`: `refund_type IN ('full', 'partial')`<br>`ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`<br>`uq_refunds_ref` | `payment_id -> payments.id`<br>`payment_allocation_id -> payment_allocations.id`<br>`requested_by_user_id -> users.id`<br>`approved_by_user_id -> users.id` | Hard ceiling: $\le$ Payment | `test_refund_ceiling_enforcement()` |
| `SubscriptionPlan` | `subscription_plans` | UUID | `plan_code` (VARCHAR 32), `name` (VARCHAR 128), `description` (TEXT), `billing_interval` (VARCHAR 16), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `features` (TEXT), `is_active` (BOOL) | `ck_plan_non_negative_price`: `price >= 0`<br>`ck_plan_billing_interval`: `billing_interval IN ('monthly', 'quarterly', 'annual')`<br>`uq_subscription_plans_code` | None | Standard DML under `db_app` | `test_subscription_plan_code_uniqueness()` |
| `ProfessionalSubscription` | `professional_subscriptions` | UUID | `professional_profile_id` (UUID), `plan_id` (UUID), `status` (VARCHAR 32), `current_period_start` (TIMESTAMPTZ), `current_period_end` (TIMESTAMPTZ), `cancel_at_period_end` (BOOL), `cancelled_at` (TIMESTAMPTZ) | `ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`<br>`ck_subscription_period_order`: `current_period_end > current_period_start`<br>`ix_prof_subscriptions_profile_status` | `professional_profile_id -> professional_profiles.id`<br>`plan_id -> subscription_plans.id` | Standard DML under `db_app` | `test_subscription_period_order()` |
| `CommissionRule` | `commission_rules` | UUID | `rule_name` (VARCHAR 128), `target_type` (VARCHAR 32), `percentage_rate` (NUMERIC 5,2), `fixed_fee` (NUMERIC 12,2), `currency` (VARCHAR 3), `effective_from` (TIMESTAMPTZ), `effective_to` (TIMESTAMPTZ), `is_active` (BOOL) | `ck_comm_rate_range`: `percentage_rate >= 0 AND percentage_rate <= 100`<br>`ck_comm_fixed_fee_non_negative`: `fixed_fee >= 0`<br>`ck_comm_target_type`: `target_type IN ('session', 'programme')` | None | Standard DML under `db_app` | `test_commission_rule_rate_range()` |
| `ProfessionalEarning` | `professional_earnings` | UUID | `professional_profile_id` (UUID), `source_type` (VARCHAR 32), `source_id` (UUID), `allocation_id` (UUID), `commission_rule_id` (UUID), `gross_amount` (NUMERIC 12,2), `platform_commission` (NUMERIC 12,2), `processing_fee` (NUMERIC 12,2), `net_earning` (NUMERIC 12,2), `currency` (VARCHAR 3), `status` (VARCHAR 32) | `ck_earning_positive_gross`: `gross_amount > 0`<br>`ck_earning_commission_non_negative`: `platform_commission >= 0`<br>`ck_earning_fee_non_negative`: `processing_fee >= 0`<br>**`ck_earning_net_calculation`**: `net_earning = gross_amount - platform_commission - processing_fee`<br>`ck_earning_status`: `status IN ('accrued', 'available', 'paid_out', 'reversed')`<br>`uq_professional_earnings_allocation_id` | `professional_profile_id -> professional_profiles.id`<br>`allocation_id -> payment_allocations.id`<br>`commission_rule_id -> commission_rules.id` | Exact arithmetic invariant | `test_professional_earning_net_math()` |

### 2.10 Module 10: Professionals & Verification (`psychhub_db.models.professionals`) — 9 Entities

| Entity / Model | Table Name | PK Type | Core Columns & Types | Check Constraints & Unique Indexes | Foreign Keys & Actions | RLS / Trigger Scope | Verification Test Signature |
|---|---|---|---|---|---|---|---|
| `ProfessionalCategory` | `professional_categories` | UUID | `code` (VARCHAR 64), `name` (VARCHAR 128), `description` (TEXT), `requires_licensing` (BOOL), `regulatory_body` (VARCHAR 255), `is_active` (BOOL) | `uq_professional_categories_code` | None | Standard DML under `db_app` | `test_professional_category_uniqueness()` |
| `ProfessionalProfile` | `professional_profiles` | UUID | `user_id` (UUID), `professional_title` (VARCHAR 128), `headline` (VARCHAR 255), `bio` (TEXT), `consultation_duration_minutes` (INT), `default_hourly_rate` (NUMERIC 12,2), `currency` (VARCHAR 3), `is_published` (BOOL) | `uq_professional_profiles_user_id`<br>`ck_pro_profile_rate`: `default_hourly_rate >= 0` | `user_id -> users.id` (CASCADE) | Standard DML under `db_app` | `test_professional_profile_one_to_one()` |
| `ProfessionalApplication` | `professional_applications` | UUID | `user_id` (UUID), `category_id` (UUID), `status` (VARCHAR 32), `personal_statement` (TEXT), `years_of_experience` (INT), `submitted_at` (TIMESTAMPTZ) | `ck_pro_app_status`: `status IN ('draft', 'submitted', 'under_review', 'resubmission_requested', 'approved', 'rejected', 'withdrawn')` | `user_id -> users.id` (CASCADE)<br>`category_id -> professional_categories.id` | Standard DML under `db_app` | `test_professional_application_status()` |
| `ApplicationReview` | `application_reviews` | UUID | `application_id` (UUID), `reviewer_user_id` (UUID), `review_status` (VARCHAR 32), `notes` (TEXT), `decision_reason` (TEXT), `reviewed_at` (TIMESTAMPTZ) | `ck_app_review_status`: `review_status IN ('pending', 'approved', 'rejected', 'more_info_required')` | `application_id -> professional_applications.id` (CASCADE)<br>`reviewer_user_id -> users.id` | Standard DML under `db_app` | `test_application_review_decisions()` |
| `ProfessionalCredential` | `professional_credentials` | UUID | `professional_profile_id` (UUID), `credential_type` (VARCHAR 64), `issuing_authority` (VARCHAR 255), `credential_number` (VARCHAR 128), `issue_date` (DATE), `expiry_date` (DATE), `verification_status` (VARCHAR 32) | `ck_credential_status`: `verification_status IN ('unverified', 'pending', 'verified', 'rejected', 'expired')` | `professional_profile_id -> professional_profiles.id` (CASCADE) | Standard DML under `db_app` | `test_credential_verification_status()` |
| `CredentialDocument` | `credential_documents` | UUID | `credential_id` (UUID), `storage_ref` (VARCHAR 512), `file_name` (VARCHAR 255), `file_size_bytes` (INT), `mime_type` (VARCHAR 100), `sha256_checksum` (VARCHAR 64), `uploaded_at` (TIMESTAMPTZ) | `ck_cred_doc_size`: `file_size_bytes > 0` | `credential_id -> professional_credentials.id` (CASCADE) | **RLS Enforced**: `p_credential_documents_access` (RESTRICTIVE). Blocked from `db_reporting`. | `test_credential_document_rls_isolation()` |
| `CredentialVerification` | `credential_verifications` | UUID | `credential_id` (UUID), `verified_by_user_id` (UUID), `verification_method` (VARCHAR 64), `verification_status` (VARCHAR 32), `notes` (TEXT), `verified_at` (TIMESTAMPTZ), `recheck_required_at` (DATE) | `ck_cred_verif_status`: `verification_status IN ('verified', 'rejected', 'inconclusive')` | `credential_id -> professional_credentials.id` (CASCADE)<br>`verified_by_user_id -> users.id` | Standard DML under `db_app` | `test_credential_verification_records()` |
| `ProfessionalAuthorization` | `professional_authorizations` | UUID | `professional_profile_id` (UUID), `authorization_status` (VARCHAR 32), `authorized_by_user_id` (UUID), `authorized_at` (TIMESTAMPTZ), `expires_at` (TIMESTAMPTZ), `restrictions` (TEXT) | `uq_professional_authorizations_profile_id`<br>`ck_pro_auth_status`: `authorization_status IN ('active', 'suspended', 'revoked', 'expired')` | `professional_profile_id -> professional_profiles.id` (CASCADE)<br>`authorized_by_user_id -> users.id` | Single active authorization | `test_professional_authorization_uniqueness()` |
| `ProfessionalService` | `professional_services` | UUID | `professional_profile_id` (UUID), `title` (VARCHAR 255), `description` (TEXT), `service_type` (VARCHAR 32), `duration_minutes` (INT), `price` (NUMERIC 12,2), `currency` (VARCHAR 3), `is_active` (BOOL) | `ck_pro_service_duration`: `duration_minutes > 0`<br>`ck_pro_service_price`: `price >= 0` | `professional_profile_id -> professional_profiles.id` (CASCADE) | Standard DML under `db_app` | `test_professional_service_duration_positive()` |

---

## 3. Transaction Boundaries, Rollback Semantics & Isolation Levels

### 3.1 Transaction Isolation Level Semantics Matrix

PsychHub operates primarily in **`READ COMMITTED`** isolation with specific financial and concurrency workflows elevating to **`REPEATABLE READ`** or **`SERIALIZABLE`**. The table below details how each anomaly behaves under PostgreSQL 18:

| Isolation Level | Dirty Read | Non-Repeatable Read | Phantom Read | Serialization Anomaly | Used By Workflows |
|---|---|---|---|---|---|
| **READ COMMITTED** (Default) | **Impossible** (PG engine never permits dirty reads) | Possible | Possible | Possible | General catalog queries, profile retrieval, notification reads |
| **REPEATABLE READ** | **Impossible** | **Impossible** (Snapshot taken at transaction start) | **Impossible** in PostgreSQL (MVCC prevents phantoms) | Possible (Write Skew) | Financial batch reports, multi-table audit exports |
| **SERIALIZABLE** | **Impossible** | **Impossible** | **Impossible** | **Impossible** (SSI engine aborts concurrent conflicting writes with `40001`) | Payout batch disbursement, ledger account balance re-calculation |

### 3.2 Transaction Boundary & Rollback Verification Tests

The SQLAlchemy transaction lifecycle must be tested against the live PostgreSQL engine using the following verification contracts:

```python
# tests/database/test_transaction_boundaries.py
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from psychhub_db.models.identity import User

@pytest.mark.asyncio
async def test_atomic_rollback_on_unhandled_exception(db_session):
    """
    Asserts that an unhandled exception rolls back all pending mutations,
    leaving the database in its exact initial state.
    """
    initial_count = (await db_session.execute(select(User))).scalars().all()
    
    with pytest.raises(RuntimeError):
        async with db_session.begin_nested(): # Savepoint / Nested Tx
            user = User(
                email="test_rollback@example.com",
                password_hash="argon2id$mocked",
                account_status="active"
            )
            db_session.add(user)
            await db_session.flush()
            raise RuntimeError("Simulated operational failure during request")
            
    # Verify no row was committed
    final_count = (await db_session.execute(
        select(User).where(User.email == "test_rollback@example.com")
    )).scalar_one_or_none()
    assert final_count is None

@pytest.mark.asyncio
async def test_nested_savepoint_rollback_preserves_outer_transaction(db_session):
    """
    Asserts that a rollback to a SAVEPOINT cancels the inner nested operation
    while allowing the parent transaction to proceed and commit cleanly.
    """
    # 1. Outer operation
    outer_user = User(email="outer_user@example.com", password_hash="hash1", account_status="active")
    db_session.add(outer_user)
    await db_session.flush()
    
    # 2. Inner nested operation that fails
    try:
        async with db_session.begin_nested():
            # Trigger duplicate email unique violation
            bad_user = User(email="outer_user@example.com", password_hash="hash2", account_status="active")
            db_session.add(bad_user)
            await db_session.flush()
    except Exception:
        # Savepoint rolled back automatically
        pass
        
    # 3. Outer transaction should still be healthy and committable
    await db_session.commit()
    
    persisted = (await db_session.execute(
        select(User).where(User.email == "outer_user@example.com")
    )).scalar_one_or_none()
    assert persisted is not None
    assert persisted.password_hash == "hash1"

@pytest.mark.asyncio
async def test_read_only_transaction_enforcement(db_session):
    """
    Asserts that SET TRANSACTION READ ONLY causes PostgreSQL to abort
    any DML attempt with SQLSTATE 25006.
    """
    await db_session.execute(text("SET TRANSACTION READ ONLY;"))
    user = User(email="readonly_violation@example.com", password_hash="hash", account_status="active")
    db_session.add(user)
    
    with pytest.raises(DBAPIError) as exc_info:
        await db_session.flush()
    assert "25006" in str(exc_info.value) or "read-only" in str(exc_info.value).lower()
    await db_session.rollback()
```

---

## 4. PostgreSQL Row-Level Security (RLS) Policy Test Matrix

PostgreSQL Row-Level Security is enabled with `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` and reinforced with **`ALTER TABLE ... FORCE ROW LEVEL SECURITY;`** across all 5 sensitive clinical and safeguarding tables. The `FORCE` directive ensures that table owners (`db_migrator` or `postgres`) cannot bypass policies when executing under the connection.

All policies are created **`AS RESTRICTIVE FOR ALL`**. In PostgreSQL, when multiple restrictive policies apply, they are combined with boolean `AND`, guaranteeing that access is denied unless every restrictive rule evaluates to `TRUE`.

### 4.1 Exhaustive Test Matrix: The 5 RLS Tables

| Table Under RLS | Policy Name | Permitted Roles & Conditions | Forbidden Roles (Must Receive 0 Rows) | RLS Enforcement Command | Negative Assertion |
|---|---|---|---|---|---|
| **`safeguarding_cases`** | `p_safeguarding_cases_access` | 1. `app.current_role = 'super_admin'`<br>2. `app.current_role = 'safeguarding_officer'` AND `EXISTS (SELECT 1 FROM safeguarding_assignments sa WHERE sa.case_id = safeguarding_cases.id AND sa.officer_user_id = current_user_id::UUID AND sa.is_active = TRUE)` | `platform_admin`, `support_agent`, `complaints_officer`, `client`, `professional`, `db_reporting` | `ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;` | Query returns `0` rows for `platform_admin` and `support_agent` even when referencing known case IDs. |
| **`safeguarding_evidence`** | `p_safeguarding_evidence_access` | 1. `app.current_role = 'super_admin'`<br>2. `app.current_role = 'safeguarding_officer'` AND active case assignment exists | `platform_admin`, `support_agent`, `billing_staff`, `client`, `db_reporting` | `ALTER TABLE safeguarding_evidence FORCE ROW LEVEL SECURITY;` | Query returns `0` rows; direct file download attempts fail closed. |
| **`intake_responses`** | `p_intake_responses_access` | 1. `app.current_role = 'super_admin'`<br>2. Submitting client: `sub.client_user_id = current_user_id::UUID`<br>3. Assigned practitioner in active relationship: `rel.professional_profile_id = pp.id AND pp.user_id = current_user_id::UUID AND rel.status = 'active'` | `platform_admin`, `support_agent`, unassigned professionals, terminated relationship professionals, other clients | `ALTER TABLE intake_responses FORCE ROW LEVEL SECURITY;` | Client A querying Client B's intake responses returns `0` rows (defeating IDOR/BOLA). |
| **`consent_records`** | `p_consent_records_access` | 1. `app.current_role = 'super_admin'`<br>2. `app.current_role = 'compliance_officer'`<br>3. Owner: `consent_records.user_id = current_user_id::UUID` | `platform_admin`, `support_agent`, unrelated practitioners, other clients | `ALTER TABLE consent_records FORCE ROW LEVEL SECURITY;` | Non-owner non-compliance user receives `0` rows. |
| **`credential_documents`** | `p_credential_documents_access` | 1. `app.current_role = 'super_admin'`<br>2. `app.current_role = 'compliance_officer'`<br>3. Owning practitioner: `pp.user_id = current_user_id::UUID` | All clients, other practitioners, general support agents, `db_reporting` | `ALTER TABLE credential_documents FORCE ROW LEVEL SECURITY;` | Practitioner A querying Practitioner B's diplomas or licenses returns `0` rows. |

### 4.2 Concrete Pytest-Asyncio Live PostgreSQL RLS Test Suite

```python
# tests/security/test_native_postgresql_rls.py
import pytest
from uuid import uuid4
from sqlalchemy import text, select
from psychhub_db.models.administration import SafeguardingCase, SafeguardingAssignment
from psychhub_db.models.engagements import IntakeResponse, IntakeSubmission, IntakeForm, ClientProfessionalRelationship

@pytest.mark.asyncio
async def test_safeguarding_case_isolation_blocks_platform_admin(pg_db_app_session, seed_safeguarding_case):
    """
    CRITICAL ACCEPTANCE TEST:
    Asserts that under role 'db_app' (NOBYPASSRLS), setting app.current_role = 'platform_admin'
    returns exactly 0 rows when querying safeguarding_cases.
    """
    case = seed_safeguarding_case
    admin_id = uuid4()
    
    # Inject context: platform_admin role
    await pg_db_app_session.execute(text("""
        SELECT set_config('app.current_user_id', :uid, true),
               set_config('app.current_role', 'platform_admin', true);
    """), {"uid": str(admin_id)})
    
    # Query table directly
    result = await pg_db_app_session.execute(
        select(SafeguardingCase).where(SafeguardingCase.id == case.id)
    )
    rows = result.scalars().all()
    
    # RLS assertion: Platform admin receives ZERO rows
    assert len(rows) == 0, "SECURITY VIOLATION: Platform admin breached safeguarding RLS boundary!"

@pytest.mark.asyncio
async def test_safeguarding_officer_access_requires_active_assignment(pg_db_app_session, seed_safeguarding_case):
    """
    Asserts that a safeguarding_officer only sees cases where sa.is_active = TRUE.
    """
    case = seed_safeguarding_case
    officer_id = uuid4()
    
    # Context as unassigned officer
    await pg_db_app_session.execute(text("""
        SELECT set_config('app.current_user_id', :uid, true),
               set_config('app.current_role', 'safeguarding_officer', true);
    """), {"uid": str(officer_id)})
    
    res_unassigned = await pg_db_app_session.execute(
        select(SafeguardingCase).where(SafeguardingCase.id == case.id)
    )
    assert len(res_unassigned.scalars().all()) == 0
    
    # Create inactive assignment (e.g. decommissioned officer)
    await pg_db_app_session.execute(text("""
        INSERT INTO safeguarding_assignments (id, case_id, officer_user_id, assigned_by_user_id, role_in_case, is_active, assigned_at)
        VALUES (:aid, :cid, :uid, :uid, 'lead_investigator', FALSE, clock_timestamp());
    """), {"aid": str(uuid4()), "cid": str(case.id), "uid": str(officer_id)})
    
    res_inactive = await pg_db_app_session.execute(
        select(SafeguardingCase).where(SafeguardingCase.id == case.id)
    )
    assert len(res_inactive.scalars().all()) == 0, "Inactive assignment must not grant RLS access"
    
    # Activate assignment
    await pg_db_app_session.execute(text("""
        UPDATE safeguarding_assignments SET is_active = TRUE WHERE case_id = :cid AND officer_user_id = :uid;
    """), {"cid": str(case.id), "uid": str(officer_id)})
    
    res_active = await pg_db_app_session.execute(
        select(SafeguardingCase).where(SafeguardingCase.id == case.id)
    )
    assert len(res_active.scalars().all()) == 1, "Active assigned officer must have RLS access"

@pytest.mark.asyncio
async def test_intake_responses_tenant_isolation(pg_db_app_session, seed_client_intake):
    """
    Asserts that Client B cannot view Client A's clinical intake responses.
    """
    intake = seed_client_intake # Owned by client_a
    client_b_id = uuid4()
    
    # Context as Client B
    await pg_db_app_session.execute(text("""
        SELECT set_config('app.current_user_id', :uid, true),
               set_config('app.current_role', 'client', true);
    """), {"uid": str(client_b_id)})
    
    result = await pg_db_app_session.execute(
        select(IntakeResponse).where(IntakeResponse.submission_id == intake.submission_id)
    )
    assert len(result.scalars().all()) == 0, "BOLA/IDOR DEFECT: Client B accessed Client A's clinical intake!"
```

---

## 5. Transaction-Local User Context & Connection Pool Sanitization

### 5.1 Transaction-Local Parameter Binding (`set_config`)

PsychHub injects user identity into PostgreSQL per transaction using:
```sql
SELECT 
    set_config('app.current_user_id', :user_id, true),
    set_config('app.current_role', :role, true),
    set_config('app.current_tenant_id', :tenant_id, true);
```
- The 3rd parameter `true` sets `is_local = true` (identical to `SET LOCAL`), ensuring that the parameters automatically revert upon transaction `COMMIT` or `ROLLBACK`.
- Parameterized binding eliminates SQL injection risks.

### 5.2 Connection Pool Sanitization Architecture

In `psychhub_db.core.engine.register_pool_listeners`:
- **`on_connect` Hook**: Sets session timezone (`SET timezone = 'UTC';`) and UTF-8 client encoding.
- **`on_checkin` Hook**: Executes when a physical connection is returned to SQLAlchemy's `QueuePool`:
  ```sql
  -- Executed in autocommit mode
  RESET ALL;
  SELECT set_config('app.current_user_id', '', false),
         set_config('app.current_role', '', false),
         set_config('app.current_tenant_id', '', false);
  ```
  If sanitization fails, `connection_record.invalidate()` is invoked immediately to destroy the physical socket and prevent cross-request context leakage.

### 5.3 Cross-Request Context Leakage Verification Test

```python
# tests/security/test_pool_sanitization.py
import pytest
from sqlalchemy import text
from uuid import uuid4

@pytest.mark.asyncio
async def test_connection_pool_sanitization_prevents_leakage(pg_engine):
    """
    Asserts that when a connection is checked in and checked out again,
    all custom GUC variables are completely cleared.
    """
    secret_user_id = str(uuid4())
    
    # 1. Connection 1 borrows socket, sets context, and returns to pool
    async with pg_engine.connect() as conn1:
        await conn1.execute(text("SELECT set_config('app.current_user_id', :uid, true);"), {"uid": secret_user_id})
        val1 = (await conn1.execute(text("SELECT current_setting('app.current_user_id', true);"))).scalar()
        assert val1 == secret_user_id
        await conn1.commit() # Trigger checkin listener with RESET ALL
        
    # 2. Connection 2 borrows socket from pool without setting context
    async with pg_engine.connect() as conn2:
        val2 = (await conn2.execute(text("SELECT current_setting('app.current_user_id', true);"))).scalar()
        assert val2 == "" or val2 is None, f"SECURITY LEAK: Pool connection retained prior context: '{val2}'"
```

---

## 6. Engine-Level PL/pgSQL Triggers & Exclusion Constraints

### 6.1 GiST Temporal Exclusion Constraint (`ex_slot_reservations_no_overlap`)

Deploys mathematical interval collision prevention via `btree_gist`:
```sql
ALTER TABLE slot_reservations
ADD CONSTRAINT ex_slot_reservations_no_overlap
EXCLUDE USING gist (
    professional_profile_id WITH =,
    tstzrange(start_time, end_time) WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```
- **Operator `WITH =`**: Equality comparison on `professional_profile_id`.
- **Operator `WITH &&`**: Temporal overlap comparison on `tstzrange(start_time, end_time)`.
- **Partial Predicate**: `WHERE (status IN ('reserved', 'confirmed'))`. Expired/released slots are excluded from the index, immediately freeing the slot.
- **SQLSTATE Error**: Raises PostgreSQL error `23P01` (`exclusion_violation`) upon collision.

### 6.2 Trigger 1: Balanced Double-Entry Ledger Enforcement (`trg_ledger_transaction_balance`)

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
```

### 6.3 Trigger 2: Immutability of Posted Ledger Entries (`trg_ledger_entry_immutable`)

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
```

### 6.4 Trigger 3: Pre-Recording Consent Verification (`trg_check_recording_consent`)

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
```

### 6.5 Concrete Trigger & GiST Pytest Verification

```python
# tests/database/test_engine_triggers.py
import pytest
from decimal import Decimal
from uuid import uuid4
from sqlalchemy.exc import DBAPIError
from sqlalchemy import text

@pytest.mark.asyncio
async def test_unbalanced_ledger_transaction_rejected_by_trigger(pg_db_session, seed_ledger_accounts):
    """
    Asserts that trg_ledger_transaction_balance aborts posting if debits != credits.
    """
    acc_cash, acc_ar = seed_ledger_accounts
    txn_id = uuid4()
    
    # 1. Insert unposted transaction
    await pg_db_session.execute(text("""
        INSERT INTO ledger_transactions (id, transaction_reference, transaction_type, description, is_posted)
        VALUES (:id, 'TXN-TEST-UNBAL', 'payment_received', 'Unbalanced test', FALSE);
    """), {"id": str(txn_id)})
    
    # 2. Insert unbalanced entries (Debit 1000, Credit 900)
    await pg_db_session.execute(text("""
        INSERT INTO ledger_entries (id, transaction_id, account_id, entry_type, amount, currency, sequence_order)
        VALUES (:e1, :tid, :a1, 'debit', 1000.00, 'KES', 1),
               (:e2, :tid, :a2, 'credit', 900.00, 'KES', 2);
    """), {"e1": str(uuid4()), "e2": str(uuid4()), "tid": str(txn_id), "a1": str(acc_cash.id), "a2": str(acc_ar.id)})
    await pg_db_session.commit()
    
    # 3. Attempt to transition is_posted to TRUE -> Trigger must raise exception
    with pytest.raises(DBAPIError) as exc_info:
        await pg_db_session.execute(text("""
            UPDATE ledger_transactions SET is_posted = TRUE WHERE id = :id;
        """), {"id": str(txn_id)})
    assert "does not balance" in str(exc_info.value)

@pytest.mark.asyncio
async def test_posted_ledger_entry_mutation_rejected_by_trigger(pg_db_session, seed_posted_ledger_txn):
    """
    Asserts that trg_ledger_entry_immutable aborts any UPDATE or DELETE on posted entries.
    """
    txn, entry1, entry2 = seed_posted_ledger_txn
    assert txn.is_posted is True
    
    with pytest.raises(DBAPIError) as exc_info:
        await pg_db_session.execute(text("""
            UPDATE ledger_entries SET amount = 5000.00 WHERE id = :eid;
        """), {"eid": str(entry1.id)})
    assert "Cannot update or delete ledger entry belonging to posted transaction" in str(exc_info.value)

@pytest.mark.asyncio
async def test_gist_temporal_exclusion_rejects_overlapping_slots(pg_db_session, seed_professional_profile):
    """
    Asserts that ex_slot_reservations_no_overlap raises 23P01 on overlapping reservations.
    """
    pro_id = seed_professional_profile.id
    client1_id = uuid4()
    client2_id = uuid4()
    service_id = uuid4()
    
    # Slot 1: 10:00 - 11:00
    await pg_db_session.execute(text("""
        INSERT INTO slot_reservations (id, professional_profile_id, client_user_id, service_id, start_time, end_time, status)
        VALUES (:id, :pid, :cid, :sid, '2026-12-01 10:00:00+03', '2026-12-01 11:00:00+03', 'reserved');
    """), {"id": str(uuid4()), "pid": str(pro_id), "cid": str(client1_id), "sid": str(service_id)})
    await pg_db_session.commit()
    
    # Slot 2: 10:30 - 11:30 (Overlapping!) -> Exclusion violation
    with pytest.raises(DBAPIError) as exc_info:
        await pg_db_session.execute(text("""
            INSERT INTO slot_reservations (id, professional_profile_id, client_user_id, service_id, start_time, end_time, status)
            VALUES (:id, :pid, :cid, :sid, '2026-12-01 10:30:00+03', '2026-12-01 11:30:00+03', 'reserved');
        """), {"id": str(uuid4()), "pid": str(pro_id), "cid": str(client2_id), "sid": str(service_id)})
    assert "23P01" in str(exc_info.value) or "ex_slot_reservations_no_overlap" in str(exc_info.value)
```

---

## 7. Database Role Segregation & Privilege Isolation

PsychHub establishes a least-privilege role hierarchy with 5 segregated roles (`setup_roles.py` / `roles.sql`):

| Database Role | Login | Superuser | Inherit | BypassRLS | Schema Privileges | Permitted Operations | Forbidden Operations |
|---|---|---|---|---|---|---|---|
| **`db_migrator`** | Yes | No | No | No | `USAGE, CREATE ON SCHEMA public` | Full DDL & DML for running Alembic migrations | Drop database, superuser administration |
| **`db_app`** | Yes | No | No | **NOBYPASSRLS** | `USAGE ON SCHEMA public` | `SELECT, INSERT, UPDATE, DELETE` on all tables; sequence usage; routine execution | DDL (`CREATE`, `ALTER`, `DROP`), `TRUNCATE`, RLS bypass |
| **`db_reporting`**| Yes | No | No | **NOBYPASSRLS** | `USAGE ON SCHEMA public` | `SELECT` on non-sensitive tables; sequence usage | DML (`INSERT`, `UPDATE`, `DELETE`), DDL, access to 11 sensitive tables |
| **`db_backup`** | Yes | No | No | **BYPASSRLS** | `USAGE ON SCHEMA public` | `pg_read_all_data` for logical `pg_dump` snapshots across all tenants/RLS | Write operations, DDL |
| **`db_test`** | Yes | No | No | No | `USAGE, CREATE ON SCHEMA public` | `CREATEDB` for test databases; granted `db_app` for `SET ROLE db_app` testing | Superuser commands |

### 7.1 Reporting Role Hardening & Remediation (DISC-01)
`roles.sql` explicitly revokes all privileges for `db_reporting` on 11 sensitive tables:
- `safeguarding_cases`
- `safeguarding_assignments` *(remediated from incorrect safeguarding_case_assignments)*
- `safeguarding_evidence` *(remediated from incorrect safeguarding_evidence_references)*
- `safeguarding_events`
- `intake_submissions`
- `intake_responses`
- `auth_sessions`
- `email_verifications`
- `password_resets`
- `security_events`
- `credential_documents`

### 7.2 Database Role Privilege Verification Test

```python
# tests/security/test_role_segregation.py
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

@pytest.mark.asyncio
async def test_db_app_cannot_execute_ddl(pg_db_app_session):
    """
    Asserts that the application role db_app cannot execute DDL commands.
    """
    with pytest.raises(DBAPIError) as exc_info:
        await pg_db_app_session.execute(text("CREATE TABLE evil_table (id int);"))
    assert "permission denied" in str(exc_info.value).lower()

@pytest.mark.asyncio
async def test_db_reporting_cannot_read_safeguarding(pg_db_reporting_session):
    """
    Asserts that db_reporting receives permission denied when querying safeguarding_cases.
    """
    with pytest.raises(DBAPIError) as exc_info:
        await pg_db_reporting_session.execute(text("SELECT * FROM safeguarding_cases;"))
    assert "permission denied" in str(exc_info.value).lower()
```

---

## 8. Summary of Verification Invariants & Pass/Fail Criteria

To achieve BE-WS14 acceptance sign-off, the database verification suite must satisfy the following zero-tolerance gates:

1. **Gate DB-01 (Engine Verification)**: 100% of RLS, GiST, trigger, and role tests execute against live PostgreSQL 15+. Zero tests executed on SQLite.
2. **Gate DB-02 (RLS Zero-Leakage)**: 100% of unauthorized queries against the 5 RLS tables return exactly 0 rows.
3. **Gate DB-03 (Double-Booking Elimination)**: GiST temporal exclusion constraint prevents overlapping reservations with zero application-level bypasses.
4. **Gate DB-04 (Double-Entry Balance)**: `trg_ledger_transaction_balance` unconditionally blocks unbalanced journal transactions.
5. **Gate DB-05 (Financial Immutability)**: `trg_ledger_entry_immutable` unconditionally blocks `UPDATE` and `DELETE` on posted ledger records.
6. **Gate DB-06 (Pool Sanitization)**: Physical connections checked in to the pool are guaranteed to execute `RESET ALL` and clear GUCs before checkout.
