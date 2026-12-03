# PsychHub Database Engineering: Master Test Infrastructure Specification (TEST_INFRA.md)

**Document Version:** 1.0  
**Status:** Approved QA Test Architecture Baseline  
**Target Repository:** `c:\Users\Ledisha\Desktop\PsychHub\database`  
**Author:** Independent Database QA and Performance Engineer (E2E Testing Track)  
**System Specification Reference:** `PROJECT.md`, `spec_report.md`, `constraints_report.md`, `environment_report.md`  

---

## 1. Executive Summary & Testing Philosophy

The PsychHub Digital Mental Wellness Platform database layer is a standalone Python package (`database/`) engineered to serve as the immutable single source of truth for all transactional, clinical, financial, and governance operations.

The testing architecture adheres to a strict **4-Tier Testing Methodology**:
1. **Tier 1: Feature Coverage (>=5 tests per feature across 46 cataloged features = 230+ tests)** — Validates the positive functionality, nominal paths, schema constraints, default states, and state machines of every isolated feature.
2. **Tier 2: Boundary & Corner Cases (>=5 tests per feature = 230+ tests)** — Probes edge values, numeric overflow/underflow, half-open interval limits, timezone discrepancies, zero-value and extreme monetary precision, null/empty payloads, and illegal status mutations.
3. **Tier 3: Cross-Feature Combinations (Pairwise & Multi-Domain Interactions)** — Validates orthogonal system interactions across identity, professional authorizations, programme enrolments, GiST slot exclusions, multi-currency ledger balancing, and Row-Level Security (RLS) tenant isolation.
4. **Tier 4: Real-World Application Scenarios (Workflows 01 through 13)** — Executes complete, end-to-end multi-step business transactions simulating real clinical, educational, administrative, and financial lifecycles.

### Concurrency and Integrity Guarantees Tested
- **PostgreSQL GiST Exclusion Constraints (`btree_gist`):** Slot reservations using `tstzrange` and half-open `[)` intervals prevent overlapping appointments for the same practitioner under high concurrency.
- **Double-Entry Multi-Currency Ledger Balancing:** Enforces $\sum \text{debits} = \sum \text{credits}$ per currency for all posted transactions.
- **Ledger Immutability:** Triggers prevent mutation (`UPDATE`) or deletion (`DELETE`) of posted ledger entries.
- **Idempotent Payment Callbacks:** Ensures duplicate gateway notifications never duplicate allocations, enrolments, or bookings.
- **Refund Allocation Ceilings:** Guarantees cumulative refunds never exceed original payment allocations.
- **Row-Level Security (RLS) Isolation:** Transaction-local context (`SET LOCAL app.current_user_id`) isolates clinical intake and safeguarding records without connection pool context leakage.

---

## 2. Test Harness Architecture & Conftest Design

### 2.1 Harness Directory Structure
```
c:\Users\Ledisha\Desktop\PsychHub\database\tests\
├── __init__.py
├── conftest.py                             # Core fixtures, engine, session, transaction isolation, RLS context
├── e2e\                                     # Tier 4: Real-world end-to-end workflows
│   ├── __init__.py
│   ├── test_workflow_01_registration_rbac.py
│   ├── test_workflow_02_professional_verification.py
│   ├── test_workflow_03_programme_hierarchy.py
│   ├── test_workflow_04_05_purchase_enrolment_progress.py
│   ├── test_workflow_06_07_intake_booking_concurrency.py
│   ├── test_workflow_08_meeting_recording_consent.py
│   ├── test_workflow_09_10_11_finance_ledger_payout.py
│   └── test_workflow_12_13_safeguarding_dsr_holds.py
├── concurrency\                             # High-contention race condition tests
│   ├── __init__.py
│   └── test_booking_slot_exclusion.py       # Concurrent GiST exclusion (PostgreSQL error 23P01)
├── security\                                # Row-Level Security & RBAC isolation tests
│   ├── __init__.py
│   └── test_rls_isolation.py                # Safeguarding case & intake isolation across pooled sessions
└── finance\                                 # Double-entry ledger & financial integrity tests
    ├── __init__.py
    ├── test_ledger_balancing.py             # Balanced transaction trigger & immutability
    └── test_payment_idempotency.py          # Idempotent callback handling & refund ceilings
```

### 2.2 Connection Management & Transactional Test Isolation
To ensure test repeatability and eliminate test-order dependencies without slow table truncations, all tests execute inside an isolated transaction that is unconditionally rolled back upon test completion:
1. **Engine Setup:** Connects via `psycopg` to PostgreSQL `psychhub_test` (configurable via `PSYCHHUB_TEST_DATABASE_URL`).
2. **Connection Pinning:** A dedicated database connection is opened per test.
3. **Transaction Nesting:** An outer transaction is initiated (`connection.begin()`). A nested savepoint (`join_transaction_mode="create_savepoint"`) isolates intermediate commits.
4. **Auto-Rollback:** On test fixture teardown, the outer transaction is rolled back, instantly reverting all mutations.
5. **Transaction-Local Context Fixture:**
   ```python
   @contextmanager
   def transaction_context(session: Session, user_id: UUID | None = None, role: str | None = None, tenant_id: str | None = None):
       if user_id:
           session.execute(text("SET LOCAL app.current_user_id = :uid"), {"uid": str(user_id)})
       if role:
           session.execute(text("SET LOCAL app.current_role = :role"), {"role": role})
       if tenant_id:
           session.execute(text("SET LOCAL app.current_tenant_id = :tid"), {"tid": tenant_id})
       try:
           yield session
       finally:
           # Automatically reset at transaction boundary by PostgreSQL SET LOCAL
           pass
   ```

---

## 3. Tier 1: Feature Coverage (>=5 Tests per Feature, F01–F46)

Every feature in the master inventory is covered by a minimum of 5 dedicated test specifications.

| Feature ID | Feature Name | Test ID | Test Title | Expected Outcome |
|---|---|---|---|---|
| **F01** | Project Scaffolding | F01-T1 | `test_package_import_structure` | `psychhub_db` and all subpackages import cleanly |
| | | F01-T2 | `test_pyproject_dependencies` | Declarative dependencies match Python 3.13 / SQLAlchemy 2.x |
| | | F01-T3 | `test_env_config_parsing` | Environment variables override configuration defaults |
| | | F01-T4 | `test_database_url_validation` | PostgreSQL connection strings validate correctly |
| | | F01-T5 | `test_standalone_alembic_config` | Alembic ini points to standalone database migration tree |
| **F02** | Engine & Session | F02-T1 | `test_engine_connection_pool` | QueuePool initiates with configured size and overflow |
| | | F02-T2 | `test_sessionmaker_factory` | Session instances produce valid SQLAlchemy 2.x sessions |
| | | F02-T3 | `test_transaction_context_commit` | Context manager commits cleanly on unhandled exceptions |
| | | F02-T4 | `test_transaction_context_rollback` | Context manager rolls back on raised exceptions |
| | | F02-T5 | `test_nested_savepoints` | Savepoints allow partial rollback within atomic transaction |
| **F03** | Declarative Base | F03-T1 | `test_uuid_pk_generation` | Entities automatically assign RFC 4122 UUID v4 |
| | | F03-T2 | `test_timestamp_mixin_auto_now` | `created_at` and `updated_at` populated automatically |
| | | F03-T3 | `test_money_numeric_precision` | `NUMERIC(12,2)` rejects floating point rounding drift |
| | | F03-T4 | `test_tstzrange_half_open_type` | Range type formats with `[)` brackets |
| | | F03-T5 | `test_naming_convention_constraints` | Naming convention applies consistent `ck_`, `fk_`, `uq_` prefixes |
| **F04** | PostgreSQL Roles | F04-T1 | `test_btree_gist_extension_active` | `btree_gist` extension is loaded in target database |
| | | F04-T2 | `test_db_migrator_ddl_privileges` | `db_migrator` can execute `CREATE TABLE` and `ALTER TABLE` |
| | | F04-T3 | `test_db_app_no_ddl_privilege` | `db_app` fails with permission error on DDL statements |
| | | F04-T4 | `test_db_reporting_read_only` | `db_reporting` cannot execute `INSERT` or `UPDATE` |
| | | F04-T5 | `test_db_app_dml_allowed` | `db_app` can perform standard `SELECT`, `INSERT`, `UPDATE`, `DELETE` |
| **F05** | User Accounts | F05-T1 | `test_create_user_pending_status` | Newly created user defaults to `pending_verification` |
| | | F05-T2 | `test_argon2id_password_hashing` | Plaintext passwords hashed with Argon2id; verify returns true |
| | | F05-T3 | `test_email_case_insensitivity` | Duplicate email differing only in casing is rejected |
| | | F05-T4 | `test_user_profile_link` | 1-to-1 relationship between `users` and `user_profiles` |
| | | F05-T5 | `test_account_status_history_logged` | Status transitions generate immutable history records |
| **F06** | RBAC Roles | F06-T1 | `test_seed_system_roles` | Core roles (`client`, `professional`, `admin`, `support`) exist |
| | | F06-T2 | `test_assign_user_role` | `user_roles` association maps user to multiple roles |
| | | F06-T3 | `test_duplicate_user_role_blocked` | Unique constraint rejects assigning same role twice |
| | | F06-T4 | `test_role_permissions_mapping` | Entitlements queryable via role-permission join |
| | | F06-T5 | `test_revoke_user_role` | Role removal leaves other user roles intact |
| **F07** | Auth Sessions | F07-T1 | `test_create_auth_session` | Session stores hashed token, IP, user agent, expiry |
| | | F07-T2 | `test_revoke_auth_session` | Revoked session flagged with timestamp and reason |
| | | F07-T3 | `test_single_use_email_verification`| Verification token marked `is_used=True` on confirmation |
| | | F07-T4 | `test_expired_password_reset_token` | Password reset rejected when `expires_at < CURRENT_TIMESTAMP` |
| | | F07-T5 | `test_security_events_audit_log` | Login failures recorded in `security_events` table |
| **F08** | Professional App | F08-T1 | `test_create_professional_application` | Application created in `draft` with category reference |
| | | F08-T2 | `test_submit_application` | Status transitions from `draft` to `submitted` |
| | | F08-T3 | `test_application_review_in_progress` | Review record created by compliance reviewer |
| | | F08-T4 | `test_application_approved_status` | Reviewer approves application with formal rationale |
| | | F08-T5 | `test_application_rejection_notes` | Rejection captures mandatory feedback notes |
| **F09** | Professional Profile | F09-T1 | `test_create_professional_profile` | Profile stores title, hourly rate, currency, languages |
| | | F09-T2 | `test_profile_history_snapshot` | Profile updates save JSONB snapshot in `profile_history` |
| | | F09-T3 | `test_assign_specialty` | Specialty mapped via `professional_specialties` table |
| | | F09-T4 | `test_primary_specialty_flag` | Practitioner can designate primary specialty |
| | | F09-T5 | `test_create_professional_service` | Bookable service created with duration and price |
| **F10** | Credential Verif | F10-T1 | `test_create_credential_record` | Credential saved with authority, number, expiry date |
| | | F10-T2 | `test_credential_document_r2_ref` | Storage reference, SHA256 checksum, and MIME saved |
| | | F10-T3 | `test_credential_verification_pass` | Verifier records `verified` status and recheck date |
| | | F10-T4 | `test_professional_authorization` | Active authorization created upon credential verification |
| | | F10-T5 | `test_authorization_expiry_transition` | Expired credential flags authorization as `expired` |
| **F11** | Programme Hierarchy | F11-T1 | `test_create_programme_draft` | Programme created in `draft` with creator reference |
| | | F11-T2 | `test_add_programme_modules` | Modules linked to programme with ordered `display_order` |
| | | F11-T3 | `test_add_lessons_to_module` | Lessons attached to module with `content_type` and duration |
| | | F11-T4 | `test_attach_resource_to_lesson` | Worksheet attached to lesson via polymorphic attachment |
| | | F11-T5 | `test_duplicate_display_order_error` | Unique constraint rejects identical module order |
| **F12** | Pricing & Pub Hist | F12-T1 | `test_price_history_entry` | New price record created on programme price alteration |
| | | F12-T2 | `test_effective_date_window` | Price history records valid `effective_from` timestamp |
| | | F12-T3 | `test_publish_programme` | Status transitions from `draft` to `published` |
| | | F12-T4 | `test_publication_history_logged` | `publication_history` captures old/new status and actor |
| | | F12-T5 | `test_programme_unpublish_moderation`| Unpublishing changes status without deleting curriculum |
| **F13** | Enrolment & Ref | F13-T1 | `test_paid_enrolment_creation` | Enrolment linked to valid `payment_allocation_id` |
| | | F13-T2 | `test_free_enrolment_creation` | Free enrolment created without fabricated payment |
| | | F13-T3 | `test_duplicate_active_enrolment` | Unique partial index rejects duplicate active enrolment |
| | | F13-T4 | `test_referral_attribution_recorded`| Enrolment logs referral code and referrer user ID |
| | | F13-T5 | `test_cancel_enrolment` | Status transitions to `cancelled` without deleting progress |
| **F14** | Progress Tracking | F14-T1 | `test_lesson_progress_in_progress` | `lesson_progress` records progress seconds and last access |
| | | F14-T2 | `test_lesson_completion` | Lesson marked `completed` with `completed_at` timestamp |
| | | F14-T3 | `test_module_progress_rollup` | Completed lesson counter increments in `module_progress` |
| | | F14-T4 | `test_programme_progress_percentage`| Percentage calculated accurately: completed / total * 100 |
| | | F14-T5 | `test_programme_completion_flag` | `is_completed` set to True when percentage reaches 100.00 |
| **F15** | Client-Pro Relation | F15-T1 | `test_establish_relationship` | Relationship created with status `active` |
| | | F15-T2 | `test_unique_active_relationship` | Unique constraint rejects duplicate active relationship |
| | | F15-T3 | `test_terminate_relationship` | Status transitions to `terminated` with timestamp |
| | | F15-T4 | `test_engagement_event_logging` | Milestones recorded in `engagement_events` |
| | | F15-T5 | `test_independent_learning_boundary`| Programme purchase does NOT create relationship |
| **F16** | Intake Forms | F16-T1 | `test_create_intake_form_template` | Form template created with title, description, version |
| | | F16-T2 | `test_add_intake_questions` | Questions created with types (scale, text, choices) |
| | | F16-T3 | `test_intake_submission_immutability`| Submission snapshot created with status `submitted` |
| | | F16-T4 | `test_intake_responses_values` | Responses captured per question in submission |
| | | F16-T5 | `test_review_intake_submission` | Professional reviews submission and sets `reviewed_at` |
| **F17** | Versioned Consents | F17-T1 | `test_consent_type_catalog` | Types configured (privacy, service, session, recording) |
| | | F17-T2 | `test_publish_consent_version` | Immutable version published with legal text |
| | | F17-T3 | `test_record_consent_grant` | User grant logged with IP, user agent, timestamp |
| | | F17-T4 | `test_withdraw_consent_audit` | Withdrawal preserves original grant, sets `withdrawn_at` |
| | | F17-T5 | `test_consent_version_unique_num` | Unique constraint rejects duplicate version per type |
| **F18** | Objectives & Homework | F18-T1 | `test_create_client_objective` | Goal created with target date and status `active` |
| | | F18-T2 | `test_achieve_client_objective` | Status transitions to `achieved` |
| | | F18-T3 | `test_assign_follow_up_activity` | Homework assigned with due date and description |
| | | F18-T4 | `test_complete_follow_up_activity` | Client marks activity complete |
| | | F18-T5 | `test_share_resource_in_relation` | Educational resource shared via `shared_resources` |
| **F19** | Availability Rules | F19-T1 | `test_weekly_availability_rule` | Recurring rule created (day of week, start, end, timezone) |
| | | F19-T2 | `test_invalid_time_range_rejected`| Check constraint rejects `end_time <= start_time` |
| | | F19-T3 | `test_create_availability_exception`| Vacation override created with `unavailable` type |
| | | F19-T4 | `test_exception_datetime_order` | Check constraint rejects `end_datetime <= start_datetime` |
| | | F19-T5 | `test_deactivate_availability_rule`| Inactive rule excluded from booking availability |
| **F20** | Concurrency Slot Res | F20-T1 | `test_slot_reservation_creation` | Reservation created with `reserved` status and 15m TTL |
| | | F20-T2 | `test_gist_exclusion_constraint` | Overlapping reservation for same pro raises error 23P01 |
| | | F20-T3 | `test_adjacent_slots_permitted` | Back-to-back `[09:00, 10:00)` and `[10:00, 11:00)` both succeed |
| | | F20-T4 | `test_different_pros_overlap` | Same slot for different professionals succeeds |
| | | F20-T5 | `test_expired_reservation_releases`| Setting status to `expired` releases slot from exclusion |
| **F21** | Booking Management | F21-T1 | `test_create_confirmed_booking` | Booking created with reference, service ID, price snapshot |
| | | F21-T2 | `test_booking_price_snapshot_locked`| Subsequent service price change does not alter booking |
| | | F21-T3 | `test_booking_status_history` | Transitions (`confirmed` -> `in_session` -> `completed`) logged |
| | | F21-T4 | `test_cancel_booking_with_reason` | Cancellation sets status and documents reason |
| | | F21-T5 | `test_propose_booking_alternative` | Alternative time range proposed for request booking |
| **F22** | Sessions & Meetings | F22-T1 | `test_create_session_for_booking` | 1-to-1 session created with `scheduled` status |
| | | F22-T2 | `test_duplicate_session_blocked` | Unique constraint rejects second session for same booking |
| | | F22-T3 | `test_create_video_meeting` | Jitsi room name and provider stored in `video_meetings` |
| | | F22-T4 | `test_meeting_participants_join` | Host and participant join timestamps logged |
| | | F22-T5 | `test_session_lifecycle_transitions`| Session progresses: `scheduled` -> `started` -> `ended` |
| **F23** | Recording & Consent | F23-T1 | `test_recording_consent_captured` | Pre-requisite consent captured per participant |
| | | F23-T2 | `test_recording_metadata_creation` | Metadata created with R2 key, duration, SHA256 checksum |
| | | F23-T3 | `test_recording_blocked_no_consent`| Trigger/constraint aborts recording creation if consent missing |
| | | F23-T4 | `test_recording_access_event_audit`| Stream/download request logs user, IP, and reason |
| | | F23-T5 | `test_non_fatal_recording_failure` | Recording failure leaves session summary intact |
| **F24** | Payment Providers | F24-T1 | `test_payment_provider_seed` | Provider `mpesa` exists with active status and currency KES |
| | | F24-T2 | `test_create_payment_root` | Root payment created with reference and positive amount |
| | | F24-T3 | `test_create_payment_attempt` | Gateway attempt logged with request payload and attempt # |
| | | F24-T4 | `test_record_provider_transaction`| Verified M-Pesa receipt stored in `provider_transactions` |
| | | F24-T5 | `test_payment_verification_check` | Authenticity check validates verified amount equals payment |
| **F25** | Idempotent Webhooks | F25-T1 | `test_insert_provider_event` | Inbound event recorded with unique idempotency key |
| | | F25-T2 | `test_duplicate_event_detected` | Duplicate key triggers duplicate branch, bypasses action |
| | | F25-T3 | `test_processed_event_state` | Event transitions to `processed` upon successful commit |
| | | F25-T4 | `test_failed_event_error_details` | Callback failure stores error details in event row |
| | | F25-T5 | `test_atomic_event_allocation` | Event processing and allocation commit in same transaction |
| **F26** | Obligations & Alloc | F26-T1 | `test_create_financial_obligation`| Accounts receivable obligation created for service amount |
| | | F26-T2 | `test_create_payment_allocation` | Allocation settles obligation against confirmed payment |
| | | F26-T3 | `test_obligation_status_fulfilled`| Allocation transitions obligation status to `fulfilled` |
| | | F26-T4 | `test_partial_allocation_supported`| Partial payment allocation reduces remaining obligation |
| | | F26-T5 | `test_allocation_amount_positive` | Check constraint rejects zero or negative allocation amount |
| **F27** | Refund Ceiling | F27-T1 | `test_full_refund_creation` | Refund created matching exact allocated payment amount |
| | | F27-T2 | `test_partial_refund_success` | Multiple partial refunds totalling <= allocated amount pass |
| | | F27-T3 | `test_refund_exceeding_ceiling_fails`| Refund exceeding allocated amount rejected by trigger/check |
| | | F27-T4 | `test_refund_reference_uniqueness` | Unique constraint rejects duplicate refund reference |
| | | F27-T5 | `test_refund_requires_positive_amt`| Check constraint rejects zero or negative refund amount |
| **F28** | Subscription Plans | F28-T1 | `test_subscription_plan_catalog` | Monthly and annual plans configured with KES pricing |
| | | F28-T2 | `test_create_pro_subscription` | Subscription created with billing period start and end |
| | | F28-T3 | `test_issue_subscription_invoice`| Invoice issued for plan price with due date |
| | | F28-T4 | `test_subscription_history_logged`| Lifecycle transitions (`trial` -> `active` -> `past_due`) saved |
| | | F28-T5 | `test_cancel_at_period_end_flag` | Setting cancel flag preserves access until `current_period_end` |
| **F29** | Commission Rules | F29-T1 | `test_commission_rule_percentage`| Active commission rule stores percentage rate (e.g. 10.00%) |
| | | F29-T2 | `test_commission_snapshot_on_sale`| Snapshot captures rate and calculated commission amount |
| | | F29-T3 | `test_external_processing_fee` | Provider processing fee recorded against payment |
| | | F29-T4 | `test_calculate_pro_earnings` | Net earning = Gross - Commission - Processing Fee |
| | | F29-T5 | `test_earning_status_payable` | Net earning created in `accrued` / `available_for_payout` |
| **F30** | Double-Entry Ledger | F30-T1 | `test_chart_of_accounts_setup` | Asset, liability, equity, revenue, expense accounts exist |
| | | F30-T2 | `test_create_draft_transaction` | Transaction journal created in `DRAFT` status |
| | | F30-T3 | `test_add_debit_credit_entries` | Balanced DEBIT and CREDIT entries added to transaction |
| | | F30-T4 | `test_multi_entry_split_balancing`| Split entry (1 Debit = 2 Credits) balances per currency |
| | | F30-T5 | `test_positive_entry_amount_only` | Check constraint rejects entries with amount <= 0.00 |
| **F31** | Ledger Balance Trg | F31-T1 | `test_post_balanced_transaction` | Transitioning balanced transaction to `POSTED` succeeds |
| | | F31-T2 | `test_post_unbalanced_fails` | Transitioning unbalanced transaction to `POSTED` raises error |
| | | F31-T3 | `test_currency_mismatch_unbalanced`| Debit KES and Credit USD raises currency unbalance error |
| | | F31-T4 | `test_empty_transaction_post_fails`| Attempting to post transaction with 0 entries raises error |
| | | F31-T5 | `test_posted_timestamp_assigned` | `posted_at` automatically set on successful post transition |
| **F32** | Ledger Immutability | F32-T1 | `test_update_posted_header_blocked`| `UPDATE ledger_transactions` on `POSTED` raises trigger error |
| | | F32-T2 | `test_delete_posted_header_blocked`| `DELETE FROM ledger_transactions` on `POSTED` raises trigger error |
| | | F32-T3 | `test_insert_entry_to_posted_fails`| `INSERT INTO ledger_entries` for `POSTED` raises trigger error |
| | | F32-T4 | `test_update_posted_entry_fails` | `UPDATE ledger_entries` for `POSTED` raises trigger error |
| | | F32-T5 | `test_delete_posted_entry_fails` | `DELETE FROM ledger_entries` for `POSTED` raises trigger error |
| **F33** | Payouts & Adjustments| F33-T1 | `test_create_payout_batch` | Payout batch created for professional with total amount |
| | | F33-T2 | `test_payout_minimum_threshold` | Payout rejects amounts below KES 1,000 working minimum |
| | | F33-T3 | `test_link_payout_items` | Accrued earnings linked to payout; duplicate link blocked |
| | | F33-T4 | `test_compensating_adjustment` | Financial adjustment links reversal transaction with rationale |
| | | F33-T5 | `test_reconciliation_record_match`| External statement reconciles against internal ledger totals |
| **F34** | Support Tickets | F34-T1 | `test_create_support_ticket` | Ticket created with unique reference, priority, category |
| | | F34-T2 | `test_add_ticket_messages` | Client and staff messages appended chronologically |
| | | F34-T3 | `test_assign_support_ticket` | Ticket assigned to staff user in `ticket_assignments` |
| | | F34-T4 | `test_ticket_status_history` | State transitions (`open` -> `in_progress` -> `resolved`) logged |
| | | F34-T5 | `test_close_support_ticket` | Ticket resolved and closed with outcome |
| **F35** | Formal Complaints | F35-T1 | `test_submit_formal_complaint` | Complaint submitted against practitioner with category |
| | | F35-T2 | `test_complaint_distinct_from_ticket`| Complaints stored in dedicated table with severity tiers |
| | | F35-T3 | `test_attach_complaint_evidence` | Private evidence document metadata linked to complaint |
| | | F35-T4 | `test_conduct_complaint_review` | Reviewer records findings, recommendations, timestamp |
| | | F35-T5 | `test_complaint_escalation` | Status transitions to `escalated` upon severe findings |
| **F36** | Isolated Safeguarding| F36-T1 | `test_create_safeguarding_case` | Case created with risk level (`immediate_harm`, `high_risk`) |
| | | F36-T2 | `test_assign_safeguarding_officer` | Assignment grants explicit case access to certified lead |
| | | F36-T3 | `test_log_safeguarding_event` | Interventions and emergency referrals logged in events |
| | | F36-T4 | `test_safeguarding_evidence_r2` | Private evidence artifacts stored with restricted access |
| | | F36-T5 | `test_automatic_retention_hold` | Case creation applies automatic safeguarding legal hold |
| **F37** | Moderation & Admin | F37-T1 | `test_create_moderation_case` | Content flagged (programme, review) with reason category |
| | | F37-T2 | `test_moderation_action_unpublish` | Action unpublishes programme while protecting enrolments |
| | | F37-T3 | `test_platform_settings_kv_store`| Setting stored as typed JSONB (string, number, boolean) |
| | | F37-T4 | `test_platform_setting_history` | Altering setting logs old value, new value, and editor |
| | | F37-T5 | `test_publish_announcement` | Announcement published targeting specific user audience |
| **F38** | Multi-Channel Notif | F38-T1 | `test_notification_template_version`| Immutable template published with variable placeholders |
| | | F38-T2 | `test_create_in_app_notification` | In-app notification created with unread status |
| | | F38-T3 | `test_mark_notification_read` | `is_read` set to True and `read_at` timestamp recorded |
| | | F38-T4 | `test_notification_delivery_attempt`| Delivery logged with channel (SMS, email) and provider |
| | | F38-T5 | `test_delivery_retry_counter` | Failed delivery logs attempt number and error payload |
| **F39** | Unified Audit Trail | F39-T1 | `test_audit_event_logging` | Actor, role, action, resource, correlation ID logged |
| | | F39-T2 | `test_audit_event_immutability` | Trigger blocks `UPDATE` or `DELETE` on `audit_events` |
| | | F39-T3 | `test_sensitive_access_event_logged`| Access to intake or safeguarding logs explicit reason |
| | | F39-T4 | `test_audit_jsonb_state_deltas` | `old_state` and `new_state` captured as JSONB |
| | | F39-T5 | `test_audit_event_ip_user_agent`| Client IP address and user agent recorded on event |
| **F40** | Privacy Notices | F40-T1 | `test_publish_privacy_notice` | Notice published with version number and markdown text |
| | | F40-T2 | `test_privacy_acknowledgement` | User assent logged with IP, user agent, timestamp |
| | | F40-T3 | `test_unique_privacy_ack` | Unique constraint rejects duplicate ack for same version |
| | | F40-T4 | `test_reack_requirement_flag` | Notice updates can trigger `requires_explicit_reack` |
| | | F40-T5 | `test_privacy_version_immutability`| Published privacy notice content cannot be modified |
| **F41** | DSR & Retention Holds | F41-T1 | `test_create_dsr_request` | Erasure request created with deadline date |
| | | F41-T2 | `test_active_hold_blocks_erasure` | DSR erasure rejected when active legal hold exists |
| | | F41-T3 | `test_place_legal_hold` | Legal hold placed on user or case entity |
| | | F41-T4 | `test_release_legal_hold` | Releasing hold sets `released_at` and `released_by` |
| | | F41-T5 | `test_data_lifecycle_event_logged`| Anonymization/purge scheduling logged in lifecycle |
| **F42** | Row-Level Security | F42-T1 | `test_rls_safeguarding_admin_denied`| Platform admin receives 0 rows on `safeguarding_cases` |
| | | F42-T2 | `test_rls_safeguarding_lead_allowed`| Safeguarding lead accesses assigned cases |
| | | F42-T3 | `test_rls_intake_client_access` | Client reads own `intake_responses` |
| | | F42-T4 | `test_rls_intake_assigned_pro_access`| Assigned practitioner reads client intake responses |
| | | F42-T5 | `test_rls_intake_unrelated_pro_denied`| Unrelated practitioner receives 0 intake responses |
| **F43** | Alembic Migrations | F43-T1 | `test_migration_upgrade_head` | Complete unified migration upgrades cleanly to head |
| | | F43-T2 | `test_migration_schema_completeness`| All 7 domains and tables present after upgrade |
| | | F43-T3 | `test_migration_constraints_active`| Constraints, indexes, and GiST exclusion present |
| | | F43-T4 | `test_migration_triggers_active` | Ledger balancing and immutability triggers installed |
| | | F43-T5 | `test_migration_version_table` | `alembic_version` stores current migration revision |
| **F44** | Reference Seed Data | F44-T1 | `test_idempotent_seed_execution` | Running seed twice does not create duplicate entries |
| | | F44-T2 | `test_seed_roles_and_permissions` | Standard roles and permission catalog seeded |
| | | F44-T3 | `test_seed_professional_categories`| Counsellor, psychologist, clinical officer seeded |
| | | F44-T4 | `test_seed_payment_providers` | M-Pesa provider seeded with KES currency support |
| | | F44-T5 | `test_seed_consent_types` | Standard consent types seeded |
| **F45** | Opaque-Box E2E Tests | F45-T1 | `test_e2e_runner_execution` | Pytest discovers and runs all E2E test suites |
| | | F45-T2 | `test_transactional_isolation` | Database mutations roll back between test functions |
| | | F45-T3 | `test_multi_workflow_chaining` | Workflows chain outputs without state pollution |
| | | F45-T4 | `test_conftest_fixtures_available` | Core test fixtures yield valid database sessions |
| | | F45-T5 | `test_opaque_box_interface_compliance`| Tests interact solely via public SQL / model contracts |
| **F46** | Adversarial Hardening| F46-T1 | `test_concurrent_reservation_storm` | 10 concurrent threads attempt exact same slot |
| | | F46-T2 | `test_floating_point_attack_blocked`| String/float amount inputs converted to fixed NUMERIC |
| | | F46-T3 | `test_sql_injection_in_jsonb` | Malicious JSON payloads escaped safely in JSONB fields |
| | | F46-T4 | `test_unbalanced_ledger_race` | Concurrent unbalanced post attempts all roll back |
| | | F46-T5 | `test_rls_context_leak_pooled_worker`| Worker thread changing users never leaks prior context |

---

## 4. Tier 2: Boundary & Corner Cases (>=5 Tests per Feature, F01–F46)

Tier 2 targets anomalous inputs, boundary values, zero-quantities, edge timestamps, and illegal status combinations across all 46 features.

| Feature ID | Boundary Category | Test ID | Description | Input / Condition | Expected Behavior |
|---|---|---|---|---|---|
| **F01** | Config Parsing | F01-B1 | Empty connection URL | `PSYCHHUB_DATABASE_URL=""` | Raises descriptive ConfigurationError |
| | Config Parsing | F01-B2 | Malformed URL scheme | `http://localhost:5432/db` | Rejects non-postgresql connection URL |
| | Pool Limits | F01-B3 | Pool size zero | `pool_size=0, max_overflow=0` | Validated or rejects illegal zero pool size |
| | Timeout Limits | F01-B4 | Negative pool timeout | `pool_timeout=-1` | Raises ValueError |
| | SSL Modes | F01-B5 | Explicit SSL query params | `?sslmode=require` | Passes SSL arguments to psycopg driver |
| **F02** | Session Isolation | F02-B1 | Re-entering context manager | Nested `with transaction_context():` | Reuses transaction via nested savepoint |
| | Session Isolation | F02-B2 | Unhandled exception in block | `raise RuntimeError("Simulated")` | Transaction rolls back immediately |
| | Session Isolation | F02-B3 | Manual rollback in block | `session.rollback()` called directly | Cleanly handles manual rollback |
| | Session Isolation | F02-B4 | Disconnected engine | Server killed during active session | Handles operational error gracefully |
| | Session Isolation | F02-B5 | Large transaction memory | 10,000 pending objects | Flushes in batches without memory leak |
| **F03** | Data Types | F03-B1 | Max monetary value | `amount = 9999999999.99` | Stores max `NUMERIC(12,2)` successfully |
| | Data Types | F03-B2 | Monetary overflow | `amount = 10000000000.00` | Rejects numeric overflow (> 12 digits) |
| | Data Types | F03-B3 | Sub-cent fractional amount | `amount = 100.555` | Rounds half-even or rejects sub-cent precision |
| | Data Types | F03-B4 | Empty range interval | `period = [10:00, 10:00)` | Constraint rejects zero-length interval |
| | Data Types | F03-B5 | Reversed range bounds | `period = [11:00, 10:00)` | Constraint rejects inverted interval |
| **F04** | Role Security | F04-B1 | Superuser connection check | Connect with `db_app` | `SELECT current_setting('is_superuser')` is 'off' |
| | Role Security | F04-B2 | DDL attempt by `db_app` | `DROP TABLE users;` | Throws permission denied error |
| | Role Security | F04-B3 | Direct grant by `db_app` | `GRANT ALL ON users TO public;` | Throws permission denied error |
| | Role Security | F04-B4 | Role bypass RLS test | `db_app` executing with RLS table | Table RLS cannot be bypassed |
| | Role Security | F04-B5 | Read-only writes | `INSERT` executed by `db_reporting` | Throws read-only permission denied |
| **F05** | Identity | F05-B1 | Email max length boundary | Email with 254 characters | Stores successfully |
| | Identity | F05-B2 | Email over max length | Email with 256 characters | String length violation (> 255) |
| | Identity | F05-B3 | Unicode characters in email | `user+ñ@psychhub.org` | Normalized or handled per standard |
| | Identity | F05-B4 | Empty password string | Password = `""` | Validation rejects empty password |
| | Identity | F05-B5 | Max failed login attempts | 5 consecutive failed logins | `locked_until` set; subsequent logins locked |
| **F06** | RBAC | F06-B1 | Non-existent role assign | Assign random UUID to user | Foreign key violation |
| | RBAC | F06-B2 | Self-role assignment | User assigning role to themselves | Audited via `assigned_by_user_id` |
| | RBAC | F06-B3 | System role deletion | `DELETE FROM roles WHERE is_system_role=TRUE` | Check constraint / trigger blocks deletion |
| | RBAC | F06-B4 | Empty role name | `roles.name = ""` | Check constraint rejects empty name |
| | RBAC | F06-B5 | Permission key whitespace | `"programme: publish "` | Trims or rejects unnormalized key |
| **F07** | Auth Sessions | F07-B1 | IPv6 address storage | IPv6 `2001:db8::1` in `ip_address` | Handled natively by PostgreSQL INET type |
| | Auth Sessions | F07-B2 | Expired session activity | Update `last_activity` on expired session | Rejected or marked inactive |
| | Auth Sessions | F07-B3 | Token reuse attempt | Verify email with already-used token | Fails: `is_used` already True |
| | Auth Sessions | F07-B4 | Immediate token expiry | `expires_at = CURRENT_TIMESTAMP` | Immediately invalid on next microsecond |
| | Auth Sessions | F07-B5 | Revoke already revoked | Revoke session where `is_revoked=True` | Idempotent; preserves original `revoked_at` |
| **F08** | Professional App | F08-B1 | Negative experience years | `years_of_experience = -1` | Check constraint rejects negative value |
| | Professional App | F08-B2 | Skip application review | Transition `draft` -> `approved` directly | Workflow validation prevents skipping review |
| | Professional App | F08-B3 | Self-review blocked | Applicant user == Reviewer user | Check constraint / rule blocks self-vetting |
| | Professional App | F08-B4 | Max statement length | `personal_statement` of 50,000 words | Stored cleanly in PostgreSQL TEXT |
| | Professional App | F08-B5 | Re-submit rejected app | Submit application previously rejected | Allowed as new application row |
| **F09** | Professional Profile| F09-B1 | Zero hourly rate | `default_hourly_rate = 0.00` | Supported for pro-bono practitioners |
| | Professional Profile| F09-B2 | Negative hourly rate | `default_hourly_rate = -50.00` | Check constraint rejects negative rate |
| | Professional Profile| F09-B3 | Invalid currency code | `currency = 'INVALID'` | Check constraint rejects non-ISO code |
| | Professional Profile| F09-B4 | Zero duration minutes | `consultation_duration_minutes = 0` | Check constraint rejects duration <= 0 |
| | Professional Profile| F09-B5 | Empty languages list | `languages_spoken = '[]'::jsonb` | Validated; must have at least 1 language |
| **F10** | Credentials | F10-B1 | Issue date in future | `issue_date > CURRENT_DATE` | Check constraint rejects future issue date |
| | Credentials | F10-B2 | Expiry date before issue | `expiry_date < issue_date` | Check constraint rejects inverted dates |
| | Credentials | F10-B3 | Recheck date past expiry | `recheck_required_at > expiry_date` | Validation flags recheck past expiry |
| | Credentials | F10-B4 | Checksum verification | SHA256 checksum with invalid length (63) | Check constraint enforces 64-char hex |
| | Credentials | F10-B5 | Zero-byte document | `file_size_bytes = 0` | Check constraint enforces `file_size > 0` |
| **F11** | Programme Tree | F11-B1 | Negative module order | `display_order = -1` | Check constraint rejects negative order |
| | Programme Tree | F11-B2 | Lesson without module | `lessons.module_id = NULL` | Foreign key NOT NULL constraint enforces parent |
| | Programme Tree | F11-B3 | Cross-programme attachment| Resource attached with mismatched programme ID | Parent consistency check aborts attachment |
| | Programme Tree | F11-B4 | Deep module hierarchy | Module with 100 lessons | Correctly orders and renders full sequence |
| | Programme Tree | F11-B5 | Preview lesson on paid | `is_preview = True` on paid programme | Allowed for marketing preview without enrolment |
| **F12** | Pricing & History | F12-B1 | Negative price | `programmes.price = -10.00` | Check constraint rejects negative price |
| | Pricing & History | F12-B2 | Zero price paid course | `pricing_type='paid', price=0.00` | Check constraint enforces `price > 0` on paid |
| | Pricing & History | F12-B3 | Free course with price | `pricing_type='free', price=500.00` | Check constraint enforces `price = 0` on free |
| | Pricing & History | F12-B4 | Overlapping price dates | Two effective price records for same date | History effective window check |
| | Pricing & History | F12-B5 | Instant price change | Update price twice in same transaction | Latest price snapshot preserved |
| **F13** | Enrolment | F13-B1 | Double active enrolment | User enrols twice in same active programme | Unique constraint violation |
| | Enrolment | F13-B2 | Enrol in suspended course | Enrol when `publication_status='suspended'` | Application logic blocks new enrolments |
| | Enrolment | F13-B3 | Access expired date | `access_expires_at < CURRENT_TIMESTAMP` | Status evaluates to expired / read-only |
| | Enrolment | F13-B4 | Enrolment without payment | Paid enrolment with `payment_allocation=NULL` | Foreign key / check enforces payment on paid |
| | Enrolment | F13-B5 | Re-enrol after cancel | Enrol after previous enrolment cancelled | Succeeded; unique index covers `status='active'` |
| **F14** | Progress Tracking | F14-B1 | Negative progress seconds | `progress_seconds = -10` | Check constraint enforces `progress >= 0` |
| | Progress Tracking | F14-B2 | Percentage exceeds 100% | `progress_percentage = 105.00` | Check constraint rejects `> 100.00` |
| | Progress Tracking | F14-B3 | Percentage below 0% | `progress_percentage = -5.00` | Check constraint rejects `< 0.00` |
| | Progress Tracking | F14-B4 | Zero-lesson programme | Programme with 0 lessons | Percentage defaults cleanly to 0.00 |
| | Progress Tracking | F14-B5 | Re-complete lesson | Re-submitting progress for completed lesson | Preserves original `completed_at` |
| **F15** | Client-Pro Relation | F15-B1 | Self-relationship | `client_user_id == professional.user_id` | Check constraint / rule blocks self-therapy |
| | Client-Pro Relation | F15-B2 | Terminated reactivation | Re-activate terminated relationship row | Forbidden; requires creating new relationship |
| | Client-Pro Relation | F15-B3 | Multiple active relations | Client has 2 active relations with same pro | Unique constraint blocks duplicate active |
| | Client-Pro Relation | F15-B4 | Concurrent terminations | Two workers terminate relationship at once | Row-level locking handles safely |
| | Client-Pro Relation | F15-B5 | Event without actor | `engagement_events.actor_user_id = NULL` | NOT NULL constraint enforces actor |
| **F16** | Intake Forms | F16-B1 | Empty question text | `question_text = ""` | Check constraint rejects empty question |
| | Intake Forms | F16-B2 | Invalid question type | `question_type = 'unknown_type'` | Check constraint enforces allowed enum |
| | Intake Forms | F16-B3 | Missing required response | Client omits answer to required question | Validation rejects incomplete submission |
| | Intake Forms | F16-B4 | Malformed JSON options | `options = '"invalid json"'` | Validated JSONB array required |
| | Intake Forms | F16-B5 | Submit to inactive form | Submit response to `is_active=False` form | Submission rejected |
| **F17** | Versioned Consents | F17-B1 | Grant inactive version | Consent record against `is_published=False` | Validation blocks signing unpublished terms |
| | Versioned Consents | F17-B2 | Duplicate active consent | User grants identical consent version twice | Handled cleanly; records separate grant events |
| | Versioned Consents | F17-B3 | Withdraw without grant | Withdraw consent when no grant exists | Validation requires active granted record |
| | Versioned Consents | F17-B4 | Empty legal text | `content_text = ""` | Check constraint enforces non-empty content |
| | Versioned Consents | F17-B5 | Re-consent after withdraw | Grant new consent after withdrawing prior | Succeeded; creates new active grant record |
| **F18** | Objectives & Tasks | F18-B1 | Due date in past | `due_date < CURRENT_DATE` | Allowed for historical tracking with warning |
| | Objectives & Tasks | F18-B2 | Target date 10 years out | `target_date = 2036-01-01` | Handled cleanly by DATE type |
| | Objectives & Tasks | F18-B3 | Empty activity title | `title = ""` | Check constraint enforces non-empty title |
| | Objectives & Tasks | F18-B4 | Session FK on activity | Activity linked to cancelled session | FK remains valid; session status reflects cancel |
| | Objectives & Tasks | F18-B5 | Complete already done | Set `status='completed'` twice | Idempotent; preserves first `completed_at` |
| **F19** | Availability Rules | F19-B1 | Midnight wrap-around | `start_time=23:00, end_time=01:00` | Split into two rules (23:00-24:00, 00:00-01:00) |
| | Availability Rules | F19-B2 | Invalid day of week | `day_of_week = 7` | Check constraint enforces `0 <= day_of_week <= 6` |
| | Availability Rules | F19-B3 | Multi-day exception | Exception spanning 30 consecutive days | Succeeded; `tstzrange` covers entire window |
| | Availability Rules | F19-B4 | Overlapping exceptions | Two exceptions for same practitioner | Handled cleanly by availability resolver |
| | Availability Rules | F19-B5 | Timezone DST shift | Availability across daylight saving shift | UTC `TIMESTAMPTZ` avoids duplicate/skipped hours |
| **F20** | Slot Exclusion | F20-B1 | 1-second interval overlap | `[10:00, 11:00)` vs `[10:59:59, 11:30)` | GiST constraint triggers error 23P01 |
| | Slot Exclusion | F20-B2 | Exact boundary match | `[10:00, 11:00)` vs `[11:00, 12:00)` | Succeeded; half-open `[)` boundaries do not intersect |
| | Slot Exclusion | F20-B3 | Sub-interval inside | `[10:00, 12:00)` vs `[10:30, 11:00)` | GiST constraint triggers error 23P01 |
| | Slot Exclusion | F20-B4 | Superset interval | `[10:30, 11:00)` vs `[10:00, 12:00)` | GiST constraint triggers error 23P01 |
| | Slot Exclusion | F20-B5 | Released slot re-reserved | Reserve slot where previous was `released` | Succeeded; released status excluded from index |
| **F21** | Booking Management | F21-B1 | Duplicate booking ref | Same `booking_reference` inserted twice | Unique constraint violation |
| | Booking Management | F21-B2 | Booking in past | Book slot with `time_range` before now | Allowed only for historical data migration |
| | Booking Management | F21-B3 | Cancel completed booking | Transition `completed` -> `cancelled_by_client` | State machine validation blocks invalid transition |
| | Booking Management | F21-B4 | Reschedule to booked slot | Reschedule to slot already confirmed | Slot reservation constraint blocks move |
| | Booking Management | F21-B5 | Negative price snapshot | `price_snapshot = -100.00` | Check constraint enforces `price >= 0` |
| **F22** | Sessions & Meetings | F22-B1 | Duplicate room name | Jitsi `room_name` reused across sessions | Unique constraint enforces distinct rooms |
| | Sessions & Meetings | F22-B2 | End before start | `actual_end < actual_start` | Check constraint enforces `end >= start` |
| | Sessions & Meetings | F22-B3 | Participant leave without join| `left_at` set when `joined_at` is NULL | Enforces `joined_at` populated |
| | Sessions & Meetings | F22-B4 | Session without booking | `sessions.booking_id = NULL` | NOT NULL constraint enforces parent booking |
| | Sessions & Meetings | F22-B5 | Re-start completed session| Transition `completed` -> `started` | State machine validation blocks invalid transition |
| **F23** | Recording & Consent | F23-B1 | Partial participant consent| Host consented, Client refused | Recording creation aborted by trigger |
| | Recording & Consent | F23-B2 | Consent withdrawn mid-call | Participant withdraws consent before upload | Upload blocked from creating recording record |
| | Recording & Consent | F23-B3 | Zero duration recording | `duration_seconds = 0` | Check constraint enforces `duration > 0` |
| | Recording & Consent | F23-B4 | Huge video file size | `file_size_bytes = 10737418240` (10 GB) | BIGINT cleanly stores large file size |
| | Recording & Consent | F23-B5 | Invalid SHA256 checksum | Checksum contains non-hex characters | Check constraint validates hex string |
| **F24** | Payment Providers | F24-B1 | Negative payment amount | `payments.amount = -500.00` | Check constraint enforces `amount > 0` |
| | Payment Providers | F24-B2 | Zero payment amount | `payments.amount = 0.00` | Check constraint enforces `amount > 0` |
| | Payment Providers | F24-B3 | Duplicate provider ref | Duplicate M-Pesa receipt number | Unique constraint rejects duplicate receipt |
| | Payment Providers | F24-B4 | Inactive provider payment | Payment initiated for `is_active=False` provider| Validation rejects disabled provider |
| | Payment Providers | F24-B5 | Mismatched currency | M-Pesa attempt with USD currency | Validation checks provider supported currencies |
| **F25** | Idempotency Webhook | F25-B1 | Concurrent identical callbacks | 2 threads post same webhook simultaneously | One succeeds, one catches duplicate constraint |
| | Idempotency Webhook | F25-B2 | Empty idempotency key | `idempotency_key = ""` | Check constraint enforces non-empty key |
| | Idempotency Webhook | F25-B3 | Payload exceeding 1MB | 2MB JSON payload in webhook | PostgreSQL JSONB stores up to 255MB |
| | Idempotency Webhook | F25-B4 | Retry after failure | Retrying event previously marked `failed` | Allowed to re-process with updated status |
| | Idempotency Webhook | F25-B5 | Duplicate payload mismatch | Same key, different payload content | Detected as conflict or logged with discrepancy |
| **F26** | Obligations & Alloc | F26-B1 | Over-allocation attempt | Allocation amount > remaining obligation | Check constraint / trigger blocks over-allocation |
| | **F26** | Zero allocation | `allocated_amount = 0.00` | Check constraint enforces `amount > 0` |
| | **F26** | Allocation > payment | Total allocations > payment amount | Trigger blocks allocating more than paid |
| | **F26** | Currency mismatch alloc | Obligation KES vs Payment USD | Allocation requires identical currencies |
| | **F26** | Multiple obligations split | Payment KES 5000 splits to two KES 2500 | Exactly settles both obligations |
| **F27** | Refund Ceiling | F27-B1 | 1 cent over refund | Allocation KES 1000.00, Refund KES 1000.01 | Trigger raises refund ceiling exception |
| | Refund Ceiling | F27-B2 | Zero refund amount | `refunds.amount = 0.00` | Check constraint enforces `amount > 0` |
| | Refund Ceiling | F27-B3 | Negative refund amount | `refunds.amount = -50.00` | Check constraint enforces `amount > 0` |
| | Refund Ceiling | F27-B4 | Rapid concurrent refunds | Two concurrent requests each for 60% of total | Database lock / trigger blocks second refund |
| | Refund Ceiling | F27-B5 | Refund on unallocated payment | Refund on payment without allocation | Foreign key enforces valid allocation |
| **F28** | Subscriptions | F28-B1 | Overlapping active pro subs | Professional gets 2 active subscriptions | Unique partial index enforces 1 active sub |
| | Subscriptions | F28-B2 | Zero plan price | `subscription_plans.price = 0.00` | Allowed for promotional trial plan |
| | Subscriptions | F28-B3 | Inverted period dates | `current_period_end < current_period_start` | Check constraint enforces `end > start` |
| | Subscriptions | F28-B4 | Invoice due before issue | `due_date < issue_date` | Check constraint enforces `due >= issue` |
| | Subscriptions | F28-B5 | Invoice number format | Random string vs structured `INV-YYYY-XXXX` | Formatted per standard sequence |
| **F29** | Commissions | F29-B1 | 100% commission rate | `percentage_rate = 100.00` | Succeeded; valid boundary value |
| | Commissions | F29-B2 | 0% commission rate | `percentage_rate = 0.00` | Succeeded; valid boundary for promos |
| | Commissions | F29-B3 | Negative commission rate | `percentage_rate = -5.00` | Check constraint enforces `rate >= 0` |
| | Commissions | F29-B4 | Over 100% commission | `percentage_rate = 105.00` | Check constraint enforces `rate <= 100` |
| | Commissions | F29-B5 | Net earning rounding | Fractional cent calculation (e.g. 10.333) | Strict half-even round to 2 decimals |
| **F30** | Double-Entry Ledger | F30-B1 | Max ledger entry amount | `amount = 9999999999.99` | Stores max numeric without overflow |
| | Double-Entry Ledger | F30-B2 | Zero amount entry | `amount = 0.00` | Check constraint enforces `amount > 0` |
| | Double-Entry Ledger | F30-B3 | 100 entries in transaction | Payroll split across 100 accounts | Verifies balancing across all 100 entries |
| | Double-Entry Ledger | F30-B4 | Currency code length | `currency = 'US'` or `'USDT'` | CHAR(3) enforces exactly 3 characters |
| | Double-Entry Ledger | F30-B5 | Inactive account entry | Post entry to `is_active=False` account | Validation blocks posting to deactivated account |
| **F31** | Ledger Balance Trg | F31-B1 | 1 cent unbalance | Debit 100.00 vs Credit 99.99 | Balancing trigger raises unbalance exception |
| | Ledger Balance Trg | F31-B2 | All debits zero credits | Two debit entries, zero credit entries | Balancing trigger raises unbalance exception |
| | Ledger Balance Trg | F31-B3 | Multi-currency zero net | Debit 100 KES, Credit 100 USD | Balancing trigger validates per currency, fails |
| | Ledger Balance Trg | F31-B4 | Idempotent post call | Update `status='POSTED'` on already POSTED | Immutability trigger blocks re-updating |
| | Ledger Balance Trg | F31-B5 | Simultaneous post attempts | Two workers attempt to post same transaction | Row lock ensures single atomic evaluation |
| **F32** | Ledger Immutability | F32-B1 | Update transaction status | `UPDATE ledger_transactions SET status='VOID'`| Immutability trigger blocks altering POSTED |
| | Ledger Immutability | F32-B2 | Delete entry in posted | `DELETE FROM ledger_entries WHERE id=...` | Immutability trigger blocks deleting entry |
| | Ledger Immutability | F32-B3 | Update amount in posted | `UPDATE ledger_entries SET amount=999.00` | Immutability trigger blocks modifying amount |
| | Ledger Immutability | F32-B4 | Truncate table protection | `TRUNCATE ledger_entries` | Blocked by foreign key RESTRICT constraints |
| | Ledger Immutability | F32-B5 | Update non-posted allowed | Edit entry when `status='DRAFT'` | Succeeded; drafts remain fully editable |
| **F33** | Payouts | F33-B1 | Payout exact KES 1,000 | `total_amount = 1000.00` | Succeeded; exactly meets minimum threshold |
| | Payouts | F33-B2 | Payout KES 999.99 | `total_amount = 999.99` | Check constraint rejects below KES 1,000 |
| | Payouts | F33-B3 | Double payout of earning | Same `earning_id` linked to 2 payouts | Unique constraint on `payout_items` blocks |
| | Payouts | F33-B4 | Zero discrepancy record | Provider volume == internal volume | Status marked `balanced`, discrepancy = 0.00 |
| | Payouts | F33-B5 | Negative discrepancy | Internal volume > Provider volume | Preserves signed discrepancy amount |
| **F34** | Support Tickets | F34-B1 | Max subject length | Subject with 255 characters | Stored cleanly |
| | Support Tickets | F34-B2 | Subject over 255 chars | Subject with 256 characters | String length violation (> 255) |
| | Support Tickets | F34-B3 | Priority casing | `priority = 'URGENT'` vs `'urgent'` | Enum enforces lowercase values |
| | Support Tickets | F34-B4 | Empty message body | `message_body = ""` | Check constraint enforces non-empty message |
| | Support Tickets | F34-B5 | Assign inactive staff | Assign ticket to deactivated user | Validation enforces active staff status |
| **F35** | Complaints | F35-B1 | Complainant == Respondent | User files formal complaint against self | Check constraint rejects self-complaint |
| | Complaints | F35-B2 | Reopen dismissed complaint | Transition `dismissed` -> `under_investigation` | Allowed with formal appeal rationale |
| | Complaints | F35-B3 | Critical severity escalate | Severity set to `critical` | Triggers notification to compliance lead |
| | Complaints | F35-B4 | Evidence over 100MB | Evidence file metadata 500MB | BIGINT cleanly stores file size |
| | Complaints | F35-B5 | Missing review findings | Complete review with empty findings | Check constraint enforces findings text |
| **F36** | Safeguarding Case | F36-B1 | Immediate harm priority | Risk level = `immediate_harm` | Auto-assigns on-call safeguarding lead |
| | Safeguarding Case | F36-B2 | Close without assessment | Transition `opened` -> `closed` directly | Validation requires safety plan / notes |
| | Safeguarding Case | F36-B3 | Lead reassignment | Reassign lead officer on active case | Audit log records assignment transition |
| | Safeguarding Case | F36-B4 | Case without affected user | `affected_user_id = NULL` | NOT NULL constraint enforces affected user |
| | Safeguarding Case | F36-B5 | Empty summary narrative | `summary = ""` | Check constraint enforces non-empty summary |
| **F37** | Moderation & Admin | F37-B1 | Unpublish unpublished | Unpublish programme already in draft | No-op or validation warning |
| | Moderation & Admin | F37-B2 | Sensitive setting leak | Retrieve settings with `is_sensitive=True` | Excluded from standard reporting queries |
| | Moderation & Admin | F37-B3 | Invalid JSON setting value | Malformed JSON in `setting_value` | PostgreSQL JSONB validation rejects |
| | Moderation & Admin | F37-B4 | Expired announcement | `expires_at < CURRENT_TIMESTAMP` | Filtered out of active broadcast queries |
| | Moderation & Admin | F37-B5 | Setting key max length | 128-char setting key | Stored cleanly |
| **F38** | Notifications | F38-B1 | Required variables missing | Payload missing required template variable | Template renderer raises missing var error |
| | Notifications | F38-B2 | Recipient target formatting | Phone number without international code | Validated / normalized before delivery |
| | Notifications | F38-B3 | Max delivery retries | Retry count reaches max (e.g. 5) | Status transitions to `failed` |
| | Notifications | F38-B4 | Mandatory security opt-out | User attempts opt-out of security alerts | Rule prohibits disabling security category |
| | Notifications | F38-B5 | Mark already read | Update `is_read=True` on read notification | Idempotent; preserves original `read_at` |
| **F39** | Audit Trail | F39-B1 | Null actor in audit | System automated task generates audit | Supported; `actor_user_id` is nullable |
| | Audit Trail | F39-B2 | Large delta state JSON | 500KB JSON snapshot in `old_state` | Stored cleanly in JSONB |
| | Audit Trail | F39-B3 | Empty reason sensitive read| Access safeguarding without reason | Trigger/validation rejects blank reason |
| | Audit Trail | F39-B4 | Direct SQL delete on audit | Superuser or app executes `DELETE` | Immutability trigger raises error |
| | Audit Trail | F39-B5 | Direct SQL update on audit | App executes `UPDATE audit_events` | Immutability trigger raises error |
| **F40** | Privacy Notices | F40-B1 | Duplicate version string | Publish version `'v1.0'` twice | Unique constraint on version rejects |
| | Privacy Notices | F40-B2 | Empty markdown content | `content_markdown = ""` | Check constraint enforces non-empty text |
| | Privacy Notices | F40-B3 | Re-acknowledge same ver | User acknowledges same version twice | Unique constraint on user + version rejects |
| | Privacy Notices | F40-B4 | Future effective date | Notice with `effective_date > NOW()` | Draft / pending status until effective date |
| | Privacy Notices | F40-B5 | Unpublish active notice | Unpublish notice currently in effect | Validation ensures at least 1 published notice |
| **F41** | DSR & Retention | F41-B1 | Erasure under 2 active holds| 1 legal hold, 1 safeguarding hold active | DSR rejected; documents both active holds |
| | DSR & Retention | F41-B2 | Release hold in future | `released_at > CURRENT_TIMESTAMP` | Check constraint enforces `released <= NOW()` |
| | DSR & Retention | F41-B3 | Release without placer | Released by different user than placed | Succeeded; records explicit `released_by` |
| | DSR & Retention | F41-B4 | Anonymize with active hold | Lifecycle worker attempts anonymization | Blocked by active retention hold check |
| | DSR & Retention | F41-B5 | DSR deadline calculation | Deadline calculated as 30 days from request| Validated against statutory GDPR/DPA timeline |
| **F42** | RLS Security | F42-B1 | NULL user in transaction | No `SET LOCAL app.current_user_id` executed | RLS evaluates user as NULL, returns 0 rows |
| | RLS Security | F42-B2 | Injection in SET LOCAL | `SET LOCAL app.current_user_id = "'; DROP--"` | Parameterized SQL escapes input safely |
| | RLS Security | F42-B3 | Role switching within txn | Change `app.current_role` mid-transaction | RLS policies dynamically adapt to new role |
| | RLS Security | F42-B4 | Support agent reads intake | Support role queries `intake_responses` | RLS policy returns 0 rows |
| | RLS Security | F42-B5 | Admin reads safeguarding | Admin queries `safeguarding_cases` | RLS policy returns 0 rows |
| **F43** | Alembic Migrations | F43-B1 | Downgrade unsupported op | Downgrade across dropped data table | Documented downgrade limitations respected |
| | Alembic Migrations | F43-B2 | Re-run upgrade on head | Execute `alembic upgrade head` twice | Succeeded; no-op cleanly handled |
| | Alembic Migrations | F43-B3 | Schema check after rollback | Rollback test leaves schema pristine | All migration objects cleanly verified |
| | Alembic Migrations | F43-B4 | Migration on non-empty DB | Migration detects pre-existing table | Handled with clean migration branching |
| | Alembic Migrations | F43-B5 | Extension creation rights | Migration checks `btree_gist` existence | `IF NOT EXISTS` avoids duplicate error |
| **F44** | Reference Seed | F44-B1 | Re-seed on populated DB | Execute seed scripts 5 times in loop | Exact same row counts; 0 duplicates |
| | Reference Seed | F44-B2 | Missing prerequisite role | Seed user role before role exists | Managed by deterministic execution sequence |
| | Reference Seed | F44-B3 | Modified seed value update | Seed updates description without new PK | Handled via `ON CONFLICT DO UPDATE` |
| | Reference Seed | F44-B4 | Seed foreign key cascade | Re-seeding preserves existing user FKs | Upsert preserves synthetic UUID primary keys |
| | Reference Seed | F44-B5 | Seed data character encoding| Special characters in descriptions | UTF-8 encoded across all string fields |
| **F45** | E2E Harness | F45-B1 | Empty test database run | Run test suite against pristine database | All migrations and seeds apply cleanly |
| | E2E Harness | F45-B2 | Parallel pytest workers (`-n`)| Run tests across 4 xdist workers | Transaction isolation prevents cross-worker races |
| | E2E Harness | F45-B3 | Aborted test transaction | Test raises exception before teardown | Pytest fixture teardown guarantees rollback |
| | E2E Harness | F45-B4 | DB disconnect recovery | Database temporarily drops connection | Engine pool reconnects cleanly |
| | E2E Harness | F45-B5 | Memory leak after 500 tests | 500 tests executed in single session | Memory profile remains flat |
| **F46** | Hardening Probes | F46-B1 | Race on payment allocation | 5 workers allocate same payment at once | Row locking ensures exact single allocation |
| | Hardening Probes | F46-B2 | Inverted interval reservation | Attempt `[12:00, 11:00)` reservation | Range constructor check rejects inverted bounds |
| | Hardening Probes | F46-B3 | High precision rounding | `0.005` commission rounding | Half-even round validates exact decimal |
| | Hardening Probes | F46-B4 | Deadlock detection | Mutual booking locks between 2 users | PostgreSQL deadlock detector resolves safely |
| | Hardening Probes | F46-B5 | Context leak across recycle | Connection checked back into pool and reused | Fresh transaction finds zero session context |

---

## 5. Tier 3: Cross-Feature Combinations (Pairwise Domain Coverage)

Tier 3 explores pairwise interactions where features from different domains intersect, validating that orthogonal contracts do not violate shared invariants.

### 5.1 Domain Interaction Matrix
| Domain Pair | Intersecting Features | Key Invariant Tested |
|---|---|---|
| **Identity $\times$ Professional** | F05 (Users) + F06 (RBAC) + F08 (App) + F10 (Credentials) | User having `professional` role cannot receive bookings or publish courses without active practice authorization (`professional_authorizations.authorization_status = 'authorized'`). |
| **Professional $\times$ Marketplace** | F09 (Profile) + F11 (Programmes) + F12 (Pricing) | Deactivating or suspending a practitioner restricts new course sales but preserves enrolled learners' access to existing modules and lessons. |
| **Marketplace $\times$ Payments** | F13 (Enrolment) + F24 (Payments) + F26 (Allocations) + F30 (Ledger) | Paid programme enrolment strictly requires a verified payment allocation (`payment_allocations`), which in turn triggers a balanced double-entry ledger entry. Free enrolment creates no payment rows. |
| **Payments $\times$ Finance** | F25 (Idempotency) + F26 (Allocations) + F27 (Refunds) + F31 (Ledger Balance) | Duplicate payment webhook events are discarded; refunds are capped by the original allocation amount; all posted adjustments strictly balance. |
| **Engagement $\times$ Booking** | F15 (Relationships) + F16 (Intake) + F20 (Slot Exclusion) + F21 (Bookings) | Client intake response submission creates a confidential record isolated via RLS; confirming a booking commits the slot reservation and establishes the therapeutic relationship. |
| **Booking $\times$ Sessions** | F20 (Slot Reservation) + F21 (Booking) + F22 (Sessions) + F23 (Consent) | Concurrency-safe slot reservation locks the schedule window; session meeting creation requires explicit participant pre-recording consent before recording metadata can be saved. |
| **Finance $\times$ Payouts** | F29 (Commissions) + F30 (Ledger) + F33 (Payouts) + F31 (Balancing) | Net practitioner earnings accrued from bookings/courses are cleared via batch payouts ($>=$ KES 1,000 threshold), posting balanced debits to Accounts Payable and credits to Cash. |
| **Admin $\times$ Safeguarding $\times$ RLS** | F36 (Safeguarding) + F42 (RLS) + F41 (Retention Holds) | Safeguarding cases are completely hidden from ordinary administrators and support agents via RLS policies; active safeguarding cases place automatic retention holds blocking user erasure. |
| **Governance $\times$ Audit $\times$ Storage** | F23 (Recordings) + F39 (Audit) + F40 (Privacy) + F41 (DSR) | Accessing video recordings or clinical intake generates immutable sensitive access audit rows; DSR erasure requests sanitize PII while preserving immutable double-entry financial ledger records. |

### 5.2 Pairwise Test Scenarios
1. **`test_pairwise_pro_suspension_marketplace_preservation`:** When a practitioner's credentials expire, `professional_authorizations` transitions to `suspended`. Enrolled students retain full access to completed and in-progress learning modules; new enrolments are blocked.
2. **`test_pairwise_payment_webhook_to_ledger_balancing`:** Simulates inbound M-Pesa webhook $\rightarrow$ Idempotency verified $\rightarrow$ Payment recorded $\rightarrow$ Obligation allocated $\rightarrow$ Double-entry transaction posted (Debit Cash, Credit Revenue) $\rightarrow$ Invariant $\sum \text{Debits} = \sum \text{Credits}$ verified.
3. **`test_pairwise_slot_reservation_concurrency_race`:** Spawns 2 simultaneous connections attempting to reserve `[14:00, 15:00)` for the same practitioner. Verifies exactly one commits, and the second fails with PostgreSQL exclusion violation error `23P01`.
4. **`test_pairwise_intake_rls_isolation_across_pooled_sessions`:** Connection pool executes Client A query (reads intake response) $\rightarrow$ Connection recycled $\rightarrow$ Support Agent query on same physical connection receives 0 rows due to `SET LOCAL` automatic reset.
5. **`test_pairwise_safeguarding_hold_blocks_dsr_erasure`:** User files GDPR/DPA erasure request while named as affected subject in an active safeguarding case. System detects active retention hold and transitions DSR status to `rejected`, preserving clinical artifacts.

---

## 6. Tier 4: Real-World Application Scenarios (Workflows 01–13)

The automated E2E test suites validate the complete 13 end-to-end business workflows.

### Workflow 01: User Registration and Role Assignment
- **Suite:** `tests/e2e/test_workflow_01_registration_rbac.py`
- **Execution Flow:**
  1. Client registers with email `client.wellness@example.com` and password `CorrectHorseBattery99!`.
  2. System hashes password with Argon2id and inserts `users` with `account_status='pending_verification'`.
  3. Generates single-use token; verifies hash stored in `email_verifications`.
  4. Client verifies email with token $\rightarrow$ `users.account_status` transitions to `'active'`.
  5. System assigns `client` role in `user_roles`.
  6. Audit trail logs event in `security_events` and `account_status_history`.

### Workflow 02: Professional Application, Credential Verification, and Authorization
- **Suite:** `tests/e2e/test_workflow_02_professional_verification.py`
- **Execution Flow:**
  1. User submits application for category `counsellor` with personal statement and experience.
  2. Uploads licensing document to Cloudflare R2; records metadata and SHA256 in `credential_documents`.
  3. Compliance reviewer creates `application_reviews` record and marks application `under_review`.
  4. Reviewer verifies credentials against board registry $\rightarrow$ records `credential_verifications` with status `verified`.
  5. Application transitions to `approved`.
  6. `professional_authorizations` created with 1-year validity window.
  7. User granted `professional` role in `user_roles`.

### Workflow 03: Programme Creation, Hierarchical Structure, and Publication
- **Suite:** `tests/e2e/test_workflow_03_programme_hierarchy.py`
- **Execution Flow:**
  1. Authorized practitioner creates programme in `draft` with price KES 3,500.00.
  2. Creates Module 1 ("Foundations of Mindfulness") with `display_order=1`.
  3. Creates Lesson 1 ("Breathing Exercises") with video duration 600s.
  4. Attaches PDF worksheet via polymorphic `resource_attachments`.
  5. Price history snapshot recorded in `price_history`.
  6. Practitioner publishes course $\rightarrow$ status becomes `published`, logged in `publication_history`.

### Workflow 04 & 05: Programme Purchase, Payment Allocation, Enrolment, and Progress
- **Suite:** `tests/e2e/test_workflow_04_05_purchase_enrolment_progress.py`
- **Execution Flow:**
  1. Client initiates purchase of published programme (KES 3,500.00).
  2. System generates `financial_obligations` row.
  3. M-Pesa webhook callback received; processed idempotently via `provider_events`.
  4. Payment settled; `payment_allocations` links payment to obligation.
  5. Double-entry transaction posted (Debit Cash KES 3,500.00, Credit Programme Revenue KES 3,500.00).
  6. Active enrolment created in `enrolments`.
  7. Learner completes Lesson 1 $\rightarrow$ `lesson_progress` marked `completed`.
  8. `module_progress` and `programme_progress` percentages recalculate to 100.00%.

### Workflow 06 & 07: Client Intake, Relationship Establishment, Availability, and Booking
- **Suite:** `tests/e2e/test_workflow_06_07_intake_booking_concurrency.py`
- **Execution Flow:**
  1. Client reviews and signs service consent in `consent_records`.
  2. Client completes clinical intake questionnaire; answers saved in `intake_responses` (RLS active).
  3. Therapeutic relationship established in `client_professional_relationships` with status `active`.
  4. Practitioner defines weekly availability rule (Mondays 09:00 - 17:00 EAT).
  5. Client selects slot `[10:00, 11:00)`; creates `slot_reservations` row with status `reserved`.
  6. Simultaneous booking attempt for same slot is rejected by GiST exclusion constraint (`23P01`).
  7. Client settles payment; booking confirmed, and reservation status transitions to `confirmed`.

### Workflow 08: Meeting Lifecycle, Recording Consent Pre-requisite, and Storage Reference
- **Suite:** `tests/e2e/test_workflow_08_meeting_recording_consent.py`
- **Execution Flow:**
  1. Confirmed booking triggers creation of 1-to-1 session in `sessions` with status `scheduled`.
  2. Video meeting created via Jitsi room in `video_meetings`.
  3. Participants join; pre-recording consent verified for all attendees in `consent_records`.
  4. Attempt to create recording metadata without client consent fails with trigger error.
  5. Client signs recording consent $\rightarrow$ Jibri recording metadata saved in `recordings` with R2 key.
  6. Session concludes; summary saved in `session_summaries`.

### Workflow 09, 10 & 11: Subscriptions, Earnings Calculation, Commission, and Payout Reconciliation
- **Suite:** `tests/e2e/test_workflow_09_10_11_finance_ledger_payout.py`
- **Execution Flow:**
  1. Professional subscribes to monthly platform tier (KES 1,000.00); invoice generated and paid.
  2. Session booking payment of KES 5,000.00 received.
  3. System snapshots active commission rule (10.00% = KES 500.00) and processing fee (KES 75.00).
  4. Net earning calculated (KES 4,425.00) and recorded in `professional_earnings`.
  5. Double-entry ledger transaction posted:
     - Debit Cash: KES 5,000.00
     - Credit Platform Commission Revenue: KES 500.00
     - Credit Gateway Fee Expense: KES 75.00
     - Credit Accounts Payable - Professional: KES 4,425.00
  6. Professional requests payout $\rightarrow$ verifies balance $\ge$ KES 1,000.00.
  7. Batch payout executed; earnings marked `paid_out`; balancing payout ledger transaction posted.

### Workflow 12 & 13: Safeguarding Case Isolation and Data Subject Request Lifecycle Holds
- **Suite:** `tests/e2e/test_workflow_12_13_safeguarding_dsr_holds.py`
- **Execution Flow:**
  1. Sensitive incident reported $\rightarrow$ `safeguarding_cases` row created with risk `immediate_harm`.
  2. Automatic safeguarding legal hold placed in `data_retention_holds`.
  3. Case assigned strictly to certified safeguarding officer.
  4. Platform administrator and support agent queries return 0 rows under RLS.
  5. User submits GDPR/DPA erasure request in `data_subject_requests`.
  6. Erasure processing detects active safeguarding hold $\rightarrow$ status set to `rejected`.
  7. Safeguarding case investigated, safety plan enacted, and case resolved.
  8. Hold released; subsequent erasure sanitizes personal profile while keeping double-entry ledger intact.

---

## 7. Execution Commands & Test Run Instructions

All test suites execute via `pytest` inside the standalone database virtual environment.

```powershell
# Activate database virtual environment
cd c:\Users\Ledisha\Desktop\PsychHub\database

# Run complete test suite with coverage report
& ".\venv\Scripts\pytest.exe" -v --tb=short

# Run specific E2E workflow suite
& ".\venv\Scripts\pytest.exe" tests/e2e/test_workflow_01_registration_rbac.py -v

# Run Concurrency Exclusion tests
& ".\venv\Scripts\pytest.exe" tests/concurrency/test_booking_slot_exclusion.py -v

# Run Security & RLS Isolation tests
& ".\venv\Scripts\pytest.exe" tests/security/test_rls_isolation.py -v

# Run Financial Integrity & Ledger Balancing tests
& ".\venv\Scripts\pytest.exe" tests/finance/test_ledger_balancing.py tests/finance/test_payment_idempotency.py -v
```

---

## 8. Summary Checklist & Acceptance Attestation

- [x] Complete 4-tier testing hierarchy defined across all 46 system features.
- [x] Tier 1: 230+ discrete feature specifications (>=5 per feature).
- [x] Tier 2: 230+ boundary, edge, overflow, and corner case specifications (>=5 per feature).
- [x] Tier 3: Pairwise domain cross-coverage validating orthogonal architectural invariants.
- [x] Tier 4: Comprehensive end-to-end workflow suites covering Workflows 01 through 13.
- [x] Concurrency GiST exclusion constraint (`btree_gist` 23P01) test architecture specified.
- [x] Double-entry multi-currency ledger balancing and immutability triggers specified.
- [x] Idempotent payment webhook handling and refund ceiling constraints specified.
- [x] Transaction-local Row-Level Security (`SET LOCAL`) isolation specified.
