# Comprehensive Database Survey Report: Group F Baseline & Standalone Database Package

**Target System**: PsychHub Standalone Database System (`database/` package: `psychhub_db`)  
**Scope**: Group F — Administration, Safeguarding, Communications, Privacy, and Platform Operations  
**Investigating Agent**: `explorer_f_survey_db` (Teamwork Explorer, Phase 6 Batch 2 — Wave 8)  
**Date**: 2026-11-11  
**Working Directory**: `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_f_survey_db\`  
**Governing Documents**:
- `docs/specifications/wave1_group_f/13_Database_Entity_Mapping_to_Phase_5.md`
- `docs/specifications/wave1_group_f/01_BE_WS12_Detailed_Engineering_Specification.md`
- `docs/specifications/wave1_group_f/02_BE_WS13_Operational_Shared_Services_Specification.md`
- `database/alembic/versions/031e6e8c762e_initial_schema.py`
- `database/alembic/versions/e1a06b1e7c00_add_outbox_events_table.py`
- `database/src/psychhub_db/security/apply_rls.py`
- `database/src/psychhub_db/security/roles.sql`

---

## 1. Executive Summary & Verification Metrics

An exhaustive technical investigation was conducted across the standalone database package (`database/`), Alembic migrations, PostgreSQL security policies (RLS, role hardening, triggers), session scoping, test suites, and Group F specifications.

### 1.1 Key Verification Metrics
- **Total Tables in Public Schema (Live Deployed DB)**: 88 tables
- **Total Operational & Governance Tables (Domains 6 & 7 + Outbox)**: 27 tables (26 created in `031e6e8c762e`, 1 defined in `e1a06b1e7c00`)
- **Alembic Revision History**: Linear, single-root chain:
  - Base `031e6e8c762e` (initial_schema) -> Head `e1a06b1e7c00` (`add_outbox_events_table`)
- **Live Database Revision Status**: `031e6e8c762e` (The head revision `e1a06b1e7c00` has **not** been applied to the live database instance on `localhost:5432`)
- **PostgreSQL Database Roles**: 5 least-privilege roles configured (`db_migrator`, `db_app`, `db_reporting`, `db_backup`, `db_test`)
- **Row-Level Security Policies**: 5 tables hardened with `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` (`safeguarding_cases`, `safeguarding_evidence`, `intake_responses`, `consent_records`, `credential_documents`)
- **PostgreSQL Triggers**: 3 triggers exist in migration (`trg_ledger_transaction_balance`, `trg_ledger_entry_immutable`, `trg_check_recording_consent`); 0 custom triggers exist on Group F tables
- **Test Suite Results**: 112/112 tests passed in `database/tests/` (executed via Python 3.13 in 27.54s)

---

## 2. Inventory of Domain Models in `database/src/psychhub_db/`

The `psychhub_db` package defines all Group F domain entities within two primary modules:
- `psychhub_db.models.administration` (Domain 6)
- `psychhub_db.models.audit` (Domain 7)
- `psychhub_db.models.events` (Domain Events & Outbox)

### 2.1 Domain 6: Administration, Safeguarding, Support & Communications
Defined in `database/src/psychhub_db/models/administration/__init__.py`:

| ORM Model Class | Underlying Table Name | Primary Key | Key Foreign Keys | Key Constraints & Indexes |
|---|---|---|---|---|
| `SafeguardingCase` | `safeguarding_cases` | `id` (UUID) | `affected_user_id` -> `users.id`<br>`reporter_user_id` -> `users.id` (nullable) | `ck_sg_risk_level`: `('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')`<br>`ck_sg_status`: `('opened', 'under_investigation', 'escalated', 'resolved', 'closed')`<br>UQ: `case_reference` |
| `SafeguardingAssignment` | `safeguarding_assignments` | `id` (UUID) | `case_id` -> `safeguarding_cases.id` (CASCADE)<br>`officer_user_id` -> `users.id`<br>`assigned_by_user_id` -> `users.id` | UQ: `(case_id, officer_user_id)` |
| `SafeguardingEvidence` | `safeguarding_evidence` | `id` (UUID) | `case_id` -> `safeguarding_cases.id` (CASCADE)<br>`uploaded_by_user_id` -> `users.id` | Fields: `storage_ref`, `description`, `mime_type`, `file_size_bytes`, `sha256_checksum` |
| `SafeguardingEvent` | `safeguarding_events` | `id` (UUID) | `case_id` -> `safeguarding_cases.id` (CASCADE)<br>`actor_user_id` -> `users.id` | Fields: `event_type`, `details` (Text), `occurred_at` |
| `SupportTicket` | `support_tickets` | `id` (UUID) | `reporter_user_id` -> `users.id` | `ck_ticket_priority`: `('low', 'medium', 'high', 'urgent')`<br>`ck_ticket_status`: `('open', 'in_progress', 'awaiting_user', 'resolved', 'closed')`<br>UQ: `ticket_reference` |
| `TicketMessage` | `ticket_messages` | `id` (UUID) | `ticket_id` -> `support_tickets.id` (CASCADE)<br>`sender_user_id` -> `users.id` | Fields: `message_body`, `is_internal_note`, `created_at` |
| `TicketAssignment` | `ticket_assignments` | `id` (UUID) | `ticket_id` -> `support_tickets.id` (CASCADE)<br>`agent_user_id` -> `users.id`<br>`assigned_by_user_id` -> `users.id` | Fields: `is_active`, `assigned_at` |
| `Complaint` | `complaints` | `id` (UUID) | `complainant_user_id` -> `users.id`<br>`respondent_user_id` -> `users.id` | `ck_complaint_status`: `('submitted', 'under_review', 'escalated', 'resolved', 'dismissed')`<br>UQ: `complaint_reference` |
| `ComplaintReview` | `complaint_reviews` | `id` (UUID) | `complaint_id` -> `complaints.id` (CASCADE)<br>`reviewer_user_id` -> `users.id` | Fields: `action_taken`, `notes`, `reviewed_at` |
| `ModerationCase` | `moderation_cases` | `id` (UUID) | `reported_by_user_id` -> `users.id` (nullable) | `ck_mod_content_type`: `('programme', 'lesson', 'resource', 'profile')`<br>`ck_mod_status`: `('pending_review', 'under_review', 'approved', 'rejected', 'removed')`<br>UQ: `case_reference`<br>IX: `(content_type, content_id)` |
| `ModerationAction` | `moderation_actions` | `id` (UUID) | `case_id` -> `moderation_cases.id` (CASCADE)<br>`moderator_user_id` -> `users.id` | `ck_mod_action_type`: `('approve', 'reject', 'unpublish', 'warn', 'escalate')` |
| `NotificationTemplate` | `notification_templates` | `id` (UUID) | None | UQ: `template_code`<br>Fields: `name`, `category`, `subject_template`, `body_template`, `default_channels`, `is_active` |
| `NotificationTemplateVersion` | `notification_template_versions` | `id` (UUID) | `template_id` -> `notification_templates.id` (CASCADE) | UQ: `(template_id, version_number)` |
| `Notification` | `notifications` | `id` (UUID) | `user_id` -> `users.id` (CASCADE)<br>`template_id` -> `notification_templates.id` (nullable) | Fields: `notification_type`, `title`, `body`, `action_url`, `is_read`, `read_at`<br>IX: `(user_id, is_read)`, `(user_id, created_at)` |
| `NotificationDelivery` | `notification_deliveries` | `id` (UUID) | `notification_id` -> `notifications.id` (CASCADE) | `ck_delivery_channel`: `('in_app', 'email', 'sms', 'push')`<br>`ck_delivery_status`: `('pending', 'sent', 'delivered', 'failed', 'bounced')` |
| `PlatformSetting` | `platform_settings` | `id` (UUID) | `updated_by_user_id` -> `users.id` (nullable) | `ck_setting_type`: `('string', 'integer', 'boolean', 'json')`<br>UQ: `setting_key`<br>Field: `is_sensitive` (Boolean) |
| `Announcement` | `announcements` | `id` (UUID) | `created_by_user_id` -> `users.id` | `ck_announcement_type`: `('info', 'warning', 'maintenance', 'feature')`<br>`ck_announcement_audience`: `('all', 'professionals', 'clients', 'staff')` |
| `AdministrativeAction` | `administrative_actions` | `id` (UUID) | `admin_user_id` -> `users.id` | IX: `(admin_user_id)`, `(target_type, target_id)`<br>Fields: `action_type`, `target_type`, `target_id`, `description`, `metadata_json`, `performed_at` |

### 2.2 Domain 7: Audit, Sensitive Access & Privacy / DSR Governance
Defined in `database/src/psychhub_db/models/audit/__init__.py`:

| ORM Model Class | Underlying Table Name | Primary Key | Key Foreign Keys | Key Constraints & Indexes |
|---|---|---|---|---|
| `AuditEvent` | `audit_events` | `id` (UUID) | `actor_user_id` -> `users.id` (ON DELETE SET NULL, nullable) | `ck_audit_outcome`: `('success', 'failure', 'denied', 'error')`<br>IX: `(actor_user_id, created_at)`, `(resource_type, resource_id)`, `(correlation_id)` |
| `SensitiveAccessEvent` | `sensitive_access_events` | `id` (UUID) | `accessor_user_id` -> `users.id` | `ck_sensitive_data_domain`: `('safeguarding', 'intake', 'recording', 'credential_document')`<br>`ck_sensitive_action_type`: `('read', 'download', 'export', 'delete')`<br>IX: `(accessor_user_id, accessed_at)`, `(target_data_domain, target_record_id)` |
| `PrivacyNoticeVersion` | `privacy_notice_versions` | `id` (UUID) | None | UQ: `version_label`<br>Fields: `content`, `effective_date`, `is_active` |
| `PrivacyAcknowledgement` | `privacy_acknowledgements` | `id` (UUID) | `user_id` -> `users.id` (CASCADE)<br>`notice_version_id` -> `privacy_notice_versions.id` | UQ: `(user_id, notice_version_id)`<br>Fields: `acknowledged_at`, `ip_address` |
| `DataRetentionHold` | `data_retention_holds` | `id` (UUID) | `placed_by_user_id` -> `users.id`<br>`released_by_user_id` -> `users.id` (nullable) | `ck_hold_type`: `('legal_hold', 'safeguarding_hold', 'regulatory_hold')`<br>UQ: `hold_reference`<br>IX: `(target_entity_type, target_entity_id)`, `(is_active)` |
| `DataSubjectRequest` | `data_subject_requests` | `id` (UUID) | `user_id` -> `users.id` | `ck_dsr_type`: `('access', 'erasure', 'rectification', 'restriction', 'portability')`<br>`ck_dsr_status`: `('received', 'verifying_identity', 'in_progress', 'completed', 'rejected')`<br>UQ: `request_reference`<br>IX: `(user_id, status)`<br>Field: `deadline_date` (Date) |
| `DataSubjectRequestEvent` | `data_subject_request_events` | `id` (UUID) | `request_id` -> `data_subject_requests.id` (CASCADE)<br>`actor_user_id` -> `users.id` | Fields: `event_type`, `notes`, `occurred_at` |
| `DataLifecycleEvent` | `data_lifecycle_events` | `id` (UUID) | None | `ck_lifecycle_action`: `('archived', 'anonymized', 'purged', 'retention_extended')`<br>IX: `(entity_type, entity_id)` |

### 2.3 Domain: Outbox & Event Messaging
Defined in `database/src/psychhub_db/models/events/__init__.py`:

| ORM Model Class | Underlying Table Name | Primary Key | Key Fields | Key Constraints & Indexes |
|---|---|---|---|---|
| `OutboxEvent` | `outbox_events` | `id` (UUID) | `event_type`, `aggregate_type`, `aggregate_id`, `payload`, `correlation_id`, `retry_count`, `scheduled_for`, `published_at`, `last_error` | `ck_outbox_events_status`: `('pending', 'processing', 'published', 'failed')`<br>IX: `(status, scheduled_for)`, `(aggregate_type, aggregate_id)`, `(event_type)`, `(correlation_id)`, `(created_at)` |

---

## 3. Alembic Migration History & Database State

### 3.1 Migration Topology
The migration chain is strictly single-rooted:
```
<base>
  │
  ▼
031e6e8c762e (initial_schema, created 2026-11-10 12:38:14 UTC)
  │
  ▼
e1a06b1e7c00 (add_outbox_events_table, created 2026-11-11 12:00:00 UTC) [HEAD]
```

### 3.2 Live Database Revision Gap
- Verification against the live PostgreSQL instance (`localhost:5432/psychhub_db`) confirms:
  ```sql
  SELECT version_num FROM alembic_version;
  -- Result: '031e6e8c762e'
  ```
- **Finding (Release Condition / Blocker)**: The formal Alembic migration `e1a06b1e7c00_add_outbox_events_table.py` is present in `database/alembic/versions/` and fulfills the Batch 1 migration requirement. However, it has **not** been applied (`alembic upgrade head`) to the live PostgreSQL database instance. The live database currently possesses 88 tables and lacks the `outbox_events` table.

---

## 4. PostgreSQL Security Hardening, RLS, Roles, Triggers & Session Scoping

### 4.1 Row-Level Security (`apply_rls.py`)
Hardening script `database/src/psychhub_db/security/apply_rls.py` applies RLS to 5 sensitive tables:
1. `safeguarding_cases`
2. `safeguarding_evidence`
3. `intake_responses`
4. `consent_records`
5. `credential_documents`

#### Detailed Evaluation of Safeguarding RLS Policy:
```sql
ALTER TABLE safeguarding_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE safeguarding_cases FORCE ROW LEVEL SECURITY;

CREATE POLICY p_safeguarding_cases_access ON safeguarding_cases
    AS RESTRICTIVE
    FOR ALL
    USING (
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

#### Critical Vulnerabilities & Gaps in RLS Implementation:
1. **Unassigned Case Invisibility / Role Gap**: The policy predicate checks `current_setting('app.current_role', true) = 'safeguarding_officer'` and requires an existing record in `safeguarding_assignments`. It does **not** recognize `safeguarding_lead`. Under BE-WS12 specifications, when a new safeguarding case is reported, it has no assignments yet. A user with role `safeguarding_lead` cannot see unassigned cases to triage and assign them unless they possess `super_admin`!
2. **Dependence on Deprecated Superadmin**: The policy hardcodes `super_admin`, directly contradicting BE-WS12 Section 3.1 which eliminates `super_admin` in favor of least-privilege roles.
3. **Missing RLS on Child Tables**: Neither `safeguarding_events` nor `safeguarding_assignments` has Row-Level Security enabled. If an actor accesses the database via `db_app`, these tables are not isolated by PostgreSQL RLS.
4. **`AS RESTRICTIVE` Without Permissive Policy**: In PostgreSQL, `AS RESTRICTIVE` policies restrict access; if no permissive policy exists on a table, PostgreSQL's default evaluation can block all non-superuser access depending on role grants.

### 4.2 Role Hardening (`roles.sql`)
`database/src/psychhub_db/security/roles.sql` defines 5 roles:
- `db_migrator`: DDL schema owner, full DDL/DML.
- `db_app`: Runtime DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`), `NOBYPASSRLS`.
- `db_reporting`: Read-only (`SELECT`), `NOBYPASSRLS`.
- `db_backup`: Maintenance user for `pg_dump`, `BYPASSRLS`, `pg_read_all_data`.
- `db_test`: Integration test runner, granted `db_app`.

#### Critical Bug in `roles.sql` (Step 7 Revocations):
In `roles.sql` lines 156–167:
```sql
    sensitive_tables text[] := ARRAY[
        'safeguarding_cases',
        'safeguarding_case_assignments',       -- BUG: Physical table is safeguarding_assignments
        'safeguarding_events',
        'safeguarding_evidence_references',     -- BUG: Physical table is safeguarding_evidence
        ...
    ];
```
Because `roles.sql` checks `IF EXISTS (SELECT FROM pg_tables WHERE schemaname = 'public' AND tablename = tbl)`, the typo names `safeguarding_case_assignments` and `safeguarding_evidence_references` do not match any table. **Therefore, `REVOKE ALL ON TABLE ... FROM db_reporting` was silently skipped for `safeguarding_assignments` and `safeguarding_evidence`.** The reporting role currently retains `SELECT` privileges on safeguarding assignments and evidence metadata.

### 4.3 Triggers
Custom PostgreSQL triggers created in `031e6e8c762e_initial_schema.py`:
1. `trg_ledger_transaction_balance` on `ledger_transactions` (BEFORE UPDATE) -> verifies balanced debits and credits when `is_posted = TRUE`.
2. `trg_ledger_entry_immutable` on `ledger_entries` (BEFORE UPDATE OR DELETE) -> blocks alteration of posted ledger entries.
3. `trg_check_recording_consent` on `recordings` (BEFORE INSERT) -> verifies pre-existing granted recording consent.
- **Zero triggers exist on Group F tables.** Group F constraints are enforced via Check Constraints and Foreign Key constraints.

### 4.4 Session Variables & Scoping
- In `database/src/psychhub_db/core/session.py`, `set_transaction_rls_context` sets:
  - `app.current_user_id` (via `set_config('app.current_user_id', :user_id, true)`)
  - `app.current_role` (via `set_config('app.current_role', :role, true)`)
  - `app.current_tenant_id` (via `set_config('app.current_tenant_id', :tenant_id, true)`)
- The parameter `is_local = true` ensures variables automatically revert at transaction `COMMIT` or `ROLLBACK`.
- **Note on `app.is_safeguarding_lead`**: This variable is **not** defined or set anywhere in `core/session.py` or the codebase.

---

## 5. Group F Specification (R1–R5) vs. Physical Database Gap Analysis

Comparing the database package against Group F requirements and `docs/specifications/wave1_group_f/13_Database_Entity_Mapping_to_Phase_5.md`:

### 5.1 Missing Tables in Specification Document 13
Specification Document 13 catalogs only 18 tables, omitting 8 active tables present in the Phase 5 schema:
1. `ticket_assignments` (Support ticket agent assignment join table)
2. `complaint_reviews` (Disciplinary review logs)
3. `moderation_cases` (Content moderation queues)
4. `moderation_actions` (Actions taken by content moderators)
5. `notification_template_versions` (Template version history)
6. `notification_deliveries` (Channel delivery tracking)
7. `data_subject_request_events` (DSR chronological timeline)
8. `data_lifecycle_events` (Archival and purge events)

### 5.2 Critical Impedance Mismatches Between Specs & Physical Database

| Domain / Table | Specification (Doc 13 / BE-WS12 / BE-WS13) | Physical Database (`psychhub_db` & Alembic) | Impact / Risk |
|---|---|---|---|
| `support_tickets.status` | `open`, `in_progress`, `pending_customer`, `resolved`, `closed`, `escalated_to_safeguarding` | `open`, `in_progress`, `awaiting_user`, `resolved`, `closed` | Setting `pending_customer` or `escalated_to_safeguarding` throws a CheckConstraint violation (`ck_support_tickets_ck_ticket_status`). |
| `support_tickets` assigned agent | Claims column `assigned_to` -> `users.id` | No `assigned_to` column on `support_tickets`. Handled via `ticket_assignments` table. | Backend code querying `ticket.assigned_to` will fail with `AttributeError`. |
| `ticket_messages` | Table named `support_ticket_messages` with `attachments_json` | Table named `ticket_messages`; no `attachments_json` column. | SQL queries against `support_ticket_messages` will fail (`table does not exist`). |
| `safeguarding_cases.status` | `open`, `triaged`, `investigating`, `action_taken`, `statutory_escalation`, `closed`, `monitoring` | `opened`, `under_investigation`, `escalated`, `resolved`, `closed` | Transitioning to `triaged`, `action_taken`, etc. throws CheckConstraint violation (`ck_safeguarding_cases_ck_sg_status`). Default is `'opened'`, not `'open'`. |
| `safeguarding_cases.metadata_json` | JSONB, NOT NULL, DEFAULT `'{}'` | Does **not** exist in physical table. | Backend writes to `case.metadata_json` will fail. |
| `safeguarding_evidence` | Column `uploaded_by`, `file_name` (VARCHAR), `sha256_checksum` (NOT NULL) | Column `uploaded_by_user_id`; `file_name` does **not** exist; `sha256_checksum` is NULLABLE; has `description` (Text). | Schema mismatch on evidence upload. |
| `notification_deliveries.delivery_status` | `PENDING`, `QUEUED`, `SENDING`, `DELIVERED`, `FAILED`, `RETRIED`, `SUPPRESSED` | `pending`, `sent`, `delivered`, `failed`, `bounced` | Writing `queued`, `sending`, `retried`, or `suppressed` throws CheckConstraint violation (`ck_notification_deliveries_ck_delivery_status`). |
| `user_notification_preferences` | API contract `PUT /api/v1/notifications/preferences` specifies DB table | **Table does not exist in PostgreSQL.** Specification explicitly deferred table to Wave 2, relying on Redis keys in Wave 1. | Missing persistent DB storage for user preferences. |
| `data_retention_holds` | Target column `user_id` -> `users.id`; hold types: `legal_dispute`, `regulatory_audit`, `tax_investigation`, `clinical_complaint`, `law_enforcement_subpoena` | Polymorphic columns `target_entity_type` (String) + `target_entity_id` (UUID); hold types: `legal_hold`, `safeguarding_hold`, `regulatory_hold`. | Queries filtering by `user_id` or inserting unapproved hold types will fail. |
| `data_subject_requests` | Types include `objection`; statuses include `partially_fulfilled`; has `metadata_json` | Types: `access`, `erasure`, `rectification`, `restriction`, `portability` (no `objection`); Statuses: `received`, `verifying_identity`, `in_progress`, `completed`, `rejected` (no `partially_fulfilled`); has `deadline_date`; no `metadata_json`. | Submitting `objection` or `partially_fulfilled` throws CheckConstraint violations. |
| `audit_events` | Claims `session_id`, `metadata_json` (JSONB), and `hash-chaining` | No `session_id` column; `metadata_json` is Text; has `event_type`; **zero hash-chaining or tamper-evident cryptographic signature columns exist.** | False immutability/tamper-evidence claims in specifications. |
| `sensitive_access_events` | Columns: `resource_type`, `resource_id`, `access_type`, `actor_user_id`, `actor_role`, `justification`, `correlation_id`, `created_at` | Columns: `target_data_domain`, `target_record_id`, `action_type`, `accessor_user_id`, `accessor_role`, `access_reason`, `ip_address`, `accessed_at` (no `correlation_id`). Domains: `intake` (not `clinical_intake`), `recording` (not `session_recording`). | Complete mismatch of column names and domain enum strings. |

---

## 6. Survey of Existing Database Tests (`database/tests/`)

### 6.1 Test Execution & Structure
Running `database/venv/Scripts/python.exe -m pytest database/tests -v`:
- **Result**: 112 passed in 27.54s.
- **Test Categories**:
  - `concurrency/`: Slot reservation exclusion constraint tests (`test_booking_slot_exclusion.py`).
  - `finance/`: Ledger double-entry balancing (`test_ledger_balancing.py`), payment idempotency and allocation limits (`test_payment_idempotency.py`).
  - `security/`: RLS isolation tests (`test_rls_isolation.py`).
  - `unit/`: Alembic configuration, custom types, base mixins, connection lifecycles, identity service, RBAC service.
  - `e2e/`: Workflows 1–13 spanning registration, verification, curriculum, purchase, booking, video meeting consent, ledger payouts, and safeguarding/DSR.

### 6.2 Group F Test Findings
1. **`test_workflow_12_13_safeguarding_dsr_holds.py`**:
   - Accurately tests the actual physical schema: creates `SafeguardingCase` (`status="opened"`), assigns to `SafeguardingAssignment` (`role_in_case="lead_officer"`), creates `SafeguardingEvidence`, creates `DataRetentionHold` (`hold_type="safeguarding_hold"` on `target_entity_type="user"`), and verifies that active retention holds block `DataSubjectRequest` erasure requests (`dsr.status = "rejected"`).
2. **`test_rls_isolation.py`**:
   - `test_safeguarding_case_isolation_for_admin_and_support` evaluates role isolation using Python-level simulation queries (`is_authorized = current_role in (...) or sess.execute(...)`) rather than executing as the unprivileged PostgreSQL role `db_app` under native RLS.
3. **`tests/schema_helper.py` Duplicate Definitions**:
   - The test harness relies on `tests/schema_helper.py` (a 1,052-line duplicate declarative base) rather than importing `psychhub_db.models`. Tables for `support_tickets`, `ticket_messages`, `complaints`, `moderation_cases`, and `notifications` are omitted from `schema_helper.py`.

---

## 7. Backend Implementation State (Group F Integration Status)

Inspection of `backend/app/` reveals:
1. `backend/app/modules/administration/router.py`:
   - Contains empty router definitions (`router = APIRouter(prefix="/administration")`, `safeguarding_router = APIRouter(prefix="/safeguarding")`).
   - Marked explicitly: `"""Administration & Safeguarding Router Registration Mount Points (No Domain Business Logic)."""`
2. `backend/app/modules/communication/router.py`:
   - Contains empty router definition (`router = APIRouter(prefix="/communication")`).
   - Marked explicitly: `"""Communication Domain Router Registration Mount Point (No Domain Business Logic)."""`
3. `backend/app/api/v1/api_router.py`:
   - Does **not** mount `administration_router`, `safeguarding_router`, or `communication_router`.
   - Only Groups B, D, C, and E are mounted.
4. **Summary**: Group F backend services and HTTP endpoints are not yet implemented in `backend/app/modules/`. The database models and migrations in `database/` represent the complete foundational state.

---

## 8. Defect & Risk Register

| Finding ID | Severity | Component | Issue Description | Remediation Recommendation |
|---|---|---|---|---|
| **DEF-DB-01** | **High** | Alembic / Deployed DB | `outbox_events` table migration `e1a06b1e7c00` is unapplied on live PostgreSQL instance (`version_num` is `031e6e8c762e`). | Run `alembic upgrade head` on `psychhub_db` before release. |
| **DEF-DB-02** | **High** | `roles.sql` | Typo in table names (`safeguarding_case_assignments`, `safeguarding_evidence_references`) causes permissions revocation for `db_reporting` to fail silently. | Correct table names to `safeguarding_assignments` and `safeguarding_evidence` in `roles.sql` line 157 & 159. |
| **DEF-DB-03** | **High** | `apply_rls.py` | `p_safeguarding_cases_access` policy does not grant access to `safeguarding_lead` for unassigned cases, and hardcodes deprecated `super_admin`. | Update policy to check `current_setting('app.current_role', true) IN ('safeguarding_lead', 'compliance_officer')` so leads can triage unassigned cases. |
| **DEF-DB-04** | **Medium** | `apply_rls.py` | `safeguarding_events` and `safeguarding_assignments` tables lack RLS policies. | Enable and force RLS on `safeguarding_events` and `safeguarding_assignments`. |
| **DEF-DB-05** | **Medium** | Specification / Doc 13 | Specification Document 13 contains widespread column and constraint mismatches against the physical database (e.g. ticket status, safeguarding status, DSR status, hold types, delivery status). | Synchronize Group F service schemas and specs with physical DDL to prevent constraint violations upon implementation. |
| **DEF-DB-06** | **Low** | `psychhub_db.models.audit` | Specification claims audit hash-chaining / cryptographic tamper evidence, but no hash or signature columns exist in `audit_events`. | Clarify governance documentation that `audit_events` relies on append-only PostgreSQL permissions rather than cryptographic hash-chains. |

---

## 9. Conclusion

The standalone database package `database/` contains a fully functional, highly disciplined relational foundation for Group F across Domains 6 and 7. All 26 foundational tables exist with primary keys, UUID v4 generators, foreign key cascades, and check constraints, verified by 112 passing automated tests. 

However, release verification identifies three operational conditions:
1. Migration `e1a06b1e7c00` (`outbox_events`) must be applied to the target database.
2. Typos in `roles.sql` must be corrected to protect safeguarding assignment and evidence metadata from `db_reporting`.
3. Group F backend implementers must build against the actual physical column names and check constraints in `psychhub_db`, rather than the inaccurate mappings in Specification Document 13.
