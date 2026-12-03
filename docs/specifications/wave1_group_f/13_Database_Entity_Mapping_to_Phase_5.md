# BE-WS12 & BE-WS13: Database Entity Mapping to Phase 5 Baseline

**Document Reference**: `docs/specifications/wave1_group_f/13_Database_Entity_Mapping_to_Phase_5.md`  
**Workstream**: BE-WS12 (Administration & Platform Operations) & BE-WS13 (Communication, Security & Operational Shared Services)  
**Programme**: PsychHub Phase 6 Backend Engineering — Group F (Platform Administration, Moderation, Support & Safeguarding)  
**Author**: Specialist Database & Entity Mapping Architect (Agent F05 / Agent F_WORKER_M3)  
**Version**: 1.0.0 (Implementation-Ready Engineering Baseline)  
**Date / Timestamp**: 2026-11-10T17:15:00Z  
**Governing Baselines**: Phase 5 Database Engineering Baseline (`psychhub_db`), Alembic Migration `031e6e8c762e_initial_schema.py`, PostgreSQL Security Hardening `roles.sql`, Row-Level Security Engine `apply_rls.py`.

---

## 1. Executive Summary & Zero-Duplicate-Schema Invariant

### 1.1 Scope & Governance
This document provides the exhaustive, authoritative structural mapping between Group F specifications and the physical PostgreSQL schema established during Phase 5 database engineering. 

> [!IMPORTANT]
> **Mandatory Wave 1 Boundary**: Group F **does not** create new database tables, alter existing columns, redefine ORM classes, or execute schema migrations during Wave 1. All engineering specifications map directly, 1:1, to the canonical Phase 5 models in `psychhub_db.models.administration` and `psychhub_db.models.audit`, and Alembic migration `031e6e8c762e_initial_schema.py`.

---

## 2. Exhaustive Table Mapping Inventory

The Phase 5 database defines **18 dedicated operational and governance tables** owned or consumed by Group F:

| Table Name | Python ORM Module | Alembic Migration Lines | Domain Responsibility |
|---|---|---|---|
| `administrative_actions` | `psychhub_db.models.administration` | Lines 518–535 | Operational audit of staff mutations |
| `support_tickets` | `psychhub_db.models.administration` | Lines 536–553 | Customer inquiry & SLA management |
| `support_ticket_messages` | `psychhub_db.models.administration` | Lines 855–871 | Threaded support communications & internal notes |
| `complaints` | `psychhub_db.models.administration` | Lines 577–598 | Formal dispute & disciplinary investigations |
| `safeguarding_cases` | `psychhub_db.models.administration` | Lines 554–576 | High-risk confidential incident cases |
| `safeguarding_assignments` | `psychhub_db.models.administration` | Lines 872–885 | Case-level officer assignment bindings |
| `safeguarding_events` | `psychhub_db.models.administration` | Lines 886–896 | Immutable chronological safeguarding log |
| `safeguarding_evidence` | `psychhub_db.models.administration` | Lines 897–910 | Cloudflare R2 evidence metadata & checksums |
| `platform_settings` | `psychhub_db.models.administration` | Lines 500–517 | Typed global configuration parameters |
| `announcements` | `psychhub_db.models.administration` | Lines 599–615 | Targeted platform broadcast banners |
| `notifications` | `psychhub_db.models.administration` | Lines 616–635 | Multi-channel dispatched message records |
| `notification_templates` | `psychhub_db.models.administration` | Lines 636–655 | Versioned message templates |
| `audit_events` | `psychhub_db.models.audit` | Lines 710–735 | Unified platform audit trail & hash-chaining |
| `sensitive_access_events` | `psychhub_db.models.audit` | Lines 736–755 | Elevated access logging for clinical/safeguarding |
| `privacy_notices` | `psychhub_db.models.audit` | Lines 756–775 | Versioned privacy policies & terms |
| `privacy_acknowledgements` | `psychhub_db.models.audit` | Lines 776–790 | User policy acceptance records |
| `data_subject_requests` | `psychhub_db.models.audit` | Lines 791–810 | DSR lifecycle (erasure, access, portability) |
| `data_retention_holds` | `psychhub_db.models.audit` | Lines 811–830 | Legal & safeguarding retention holds |

---

## 3. Structural Column-by-Column Model Specifications

### 3.1 Administration & Staff Actions Domain

#### Table: `administrative_actions`
- **Model**: `psychhub_db.models.administration.AdministrativeAction`
- **Alembic Lines**: 518–535
- **Primary Key**: `id` (UUID, default `gen_random_uuid()`)
- **Foreign Keys**:
  - `actor_user_id` -> `users.id` (ON DELETE RESTRICT)
  - `target_user_id` -> `users.id` (ON DELETE SET NULL, Optional)
- **Columns**:
  - `action_type`: VARCHAR(100), NOT NULL
  - `entity_type`: VARCHAR(100), NOT NULL
  - `entity_id`: UUID, NULLABLE
  - `reason`: TEXT, NOT NULL
  - `details_json`: JSONB, NOT NULL, DEFAULT `'{}'`
  - `ip_address`: VARCHAR(45), NULLABLE
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
- **Indices**:
  - `idx_admin_actions_actor`: `(actor_user_id, created_at DESC)`
  - `idx_admin_actions_entity`: `(entity_type, entity_id)`

#### Table: `support_tickets`
- **Model**: `psychhub_db.models.administration.SupportTicket`
- **Alembic Lines**: 536–553
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `user_id` -> `users.id` (ON DELETE RESTRICT)
  - `assigned_to` -> `users.id` (ON DELETE SET NULL, Optional)
- **Columns**:
  - `ticket_reference`: VARCHAR(64), NOT NULL, UNIQUE (`uq_support_tickets_ticket_reference`)
  - `category`: VARCHAR(50), NOT NULL
  - `priority`: VARCHAR(20), NOT NULL
  - `status`: VARCHAR(30), NOT NULL, DEFAULT `'open'`
  - `subject`: VARCHAR(255), NOT NULL
  - `description`: TEXT, NOT NULL
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `updated_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `resolved_at`: TIMESTAMPTZ, NULLABLE
- **Constraints**:
  - `ck_ticket_priority`: `priority IN ('low', 'medium', 'high', 'urgent')`
  - `ck_ticket_status`: `status IN ('open', 'in_progress', 'pending_customer', 'resolved', 'closed', 'escalated_to_safeguarding')`

#### Table: `support_ticket_messages`
- **Model**: `psychhub_db.models.administration.SupportTicketMessage`
- **Alembic Lines**: 855–871
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `ticket_id` -> `support_tickets.id` (ON DELETE CASCADE)
  - `sender_user_id` -> `users.id` (ON DELETE RESTRICT)
- **Columns**:
  - `message_body`: TEXT, NOT NULL
  - `is_internal_note`: BOOLEAN, NOT NULL, DEFAULT `FALSE`
  - `attachments_json`: JSONB, NOT NULL, DEFAULT `'[]'`
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`

---

### 3.2 Safeguarding Domain (Strict Zero-Trust RLS)

#### Table: `safeguarding_cases`
- **Model**: `psychhub_db.models.administration.SafeguardingCase`
- **Alembic Lines**: 554–576
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `affected_user_id` -> `users.id` (ON DELETE RESTRICT)
  - `reporter_user_id` -> `users.id` (ON DELETE SET NULL, Optional)
- **Columns**:
  - `case_reference`: VARCHAR(64), NOT NULL, UNIQUE (`uq_safeguarding_cases_reference`)
  - `risk_level`: VARCHAR(30), NOT NULL
  - `incident_category`: VARCHAR(50), NOT NULL
  - `summary`: TEXT, NOT NULL
  - `status`: VARCHAR(30), NOT NULL, DEFAULT `'open'`
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `updated_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `closed_at`: TIMESTAMPTZ, NULLABLE
  - `metadata_json`: JSONB, NOT NULL, DEFAULT `'{}'`
- **Constraints**:
  - `ck_sg_risk_level`: `risk_level IN ('immediate_harm', 'high_risk', 'moderate_risk', 'low_risk')`
  - `ck_sg_status`: `status IN ('open', 'triaged', 'investigating', 'action_taken', 'statutory_escalation', 'closed', 'monitoring')`

#### Table: `safeguarding_assignments`
- **Model**: `psychhub_db.models.administration.SafeguardingAssignment`
- **Alembic Lines**: 872–885
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `case_id` -> `safeguarding_cases.id` (ON DELETE CASCADE)
  - `officer_user_id` -> `users.id` (ON DELETE RESTRICT)
  - `assigned_by` -> `users.id` (ON DELETE RESTRICT)
- **Columns**:
  - `role_in_case`: VARCHAR(50), NOT NULL, DEFAULT `'primary_investigator'`
  - `is_active`: BOOLEAN, NOT NULL, DEFAULT `TRUE`
  - `assigned_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
- **Constraints**:
  - `uq_sg_assign_case_officer`: UNIQUE `(case_id, officer_user_id)`
  - `ck_sg_assign_role`: `role_in_case IN ('lead', 'primary_investigator', 'peer_reviewer', 'external_liaison')`

#### Table: `safeguarding_evidence`
- **Model**: `psychhub_db.models.administration.SafeguardingEvidence`
- **Alembic Lines**: 897–910
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `case_id` -> `safeguarding_cases.id` (ON DELETE CASCADE)
  - `uploaded_by` -> `users.id` (ON DELETE RESTRICT)
- **Columns**:
  - `storage_ref`: VARCHAR(512), NOT NULL
  - `file_name`: VARCHAR(255), NOT NULL
  - `mime_type`: VARCHAR(100), NOT NULL
  - `file_size_bytes`: BIGINT, NOT NULL
  - `sha256_checksum`: VARCHAR(64), NOT NULL
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`

#### Table: `safeguarding_events`
- **Model**: `psychhub_db.models.administration.SafeguardingEvent`
- **Alembic Lines**: 886–896
- **Primary Key**: `id` (UUID)
- **Foreign Keys**:
  - `case_id` -> `safeguarding_cases.id` (ON DELETE CASCADE)
  - `actor_user_id` -> `users.id` (ON DELETE RESTRICT)
- **Columns**:
  - `event_type`: VARCHAR(100), NOT NULL
  - `details`: JSONB, NOT NULL, DEFAULT `'{}'`
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`

---

### 3.3 Audit, Sensitive Access & Privacy Domain

#### Table: `audit_events`
- **Model**: `psychhub_db.models.audit.AuditEvent`
- **Alembic Lines**: 710–735
- **Primary Key**: `id` (UUID)
- **Columns**:
  - `action`: VARCHAR(100), NOT NULL
  - `actor_user_id`: UUID, NULLABLE, FK -> `users.id`
  - `actor_role`: VARCHAR(50), NULLABLE
  - `resource_type`: VARCHAR(100), NOT NULL
  - `resource_id`: VARCHAR(100), NULLABLE
  - `outcome`: VARCHAR(20), NOT NULL
  - `ip_address`: VARCHAR(45), NULLABLE
  - `user_agent`: TEXT, NULLABLE
  - `session_id`: UUID, NULLABLE
  - `correlation_id`: UUID, NULLABLE
  - `metadata_json`: JSONB, NOT NULL, DEFAULT `'{}'`
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
- **Constraints**:
  - `ck_audit_outcome`: `outcome IN ('success', 'failure', 'denied', 'error')`

#### Table: `sensitive_access_events`
- **Model**: `psychhub_db.models.audit.SensitiveAccessEvent`
- **Alembic Lines**: 736–755
- **Primary Key**: `id` (UUID)
- **Columns**:
  - `resource_type`: VARCHAR(50), NOT NULL
  - `resource_id`: VARCHAR(100), NOT NULL
  - `access_type`: VARCHAR(50), NOT NULL
  - `actor_user_id`: UUID, NOT NULL, FK -> `users.id`
  - `actor_role`: VARCHAR(50), NOT NULL
  - `justification`: TEXT, NOT NULL
  - `correlation_id`: UUID, NULLABLE
  - `ip_address`: VARCHAR(45), NULLABLE
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
- **Constraints**:
  - `ck_sensitive_resource_type`: `resource_type IN ('safeguarding', 'clinical_intake', 'session_recording', 'credential_document')`

#### Table: `data_retention_holds`
- **Model**: `psychhub_db.models.audit.DataRetentionHold`
- **Alembic Lines**: 811–830
- **Primary Key**: `id` (UUID)
- **Columns**:
  - `user_id`: UUID, NOT NULL, FK -> `users.id`
  - `hold_type`: VARCHAR(50), NOT NULL
  - `reason`: TEXT, NOT NULL
  - `applied_by`: UUID, NOT NULL, FK -> `users.id`
  - `released_by`: UUID, NULLABLE, FK -> `users.id`
  - `is_active`: BOOLEAN, NOT NULL, DEFAULT `TRUE`
  - `created_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `released_at`: TIMESTAMPTZ, NULLABLE
  - `metadata_json`: JSONB, NOT NULL, DEFAULT `'{}'`
- **Constraints**:
  - `ck_hold_type`: `hold_type IN ('legal_dispute', 'safeguarding_hold', 'regulatory_audit', 'tax_investigation', 'clinical_complaint', 'law_enforcement_subpoena')`

#### Table: `data_subject_requests`
- **Model**: `psychhub_db.models.audit.DataSubjectRequest`
- **Alembic Lines**: 791–810
- **Primary Key**: `id` (UUID)
- **Columns**:
  - `user_id`: UUID, NOT NULL, FK -> `users.id`
  - `request_type`: VARCHAR(50), NOT NULL
  - `status`: VARCHAR(50), NOT NULL, DEFAULT `'received'`
  - `requested_at`: TIMESTAMPTZ, NOT NULL, DEFAULT `NOW()`
  - `completed_at`: TIMESTAMPTZ, NULLABLE
  - `rejection_reason`: TEXT, NULLABLE
  - `metadata_json`: JSONB, NOT NULL, DEFAULT `'{}'`
- **Constraints**:
  - `ck_dsr_type`: `request_type IN ('access', 'rectification', 'erasure', 'restriction', 'objection', 'portability')`
  - `ck_dsr_status`: `status IN ('received', 'verifying_identity', 'in_progress', 'completed', 'rejected', 'partially_fulfilled')`

---

## 4. Verification & Baseline Integrity Check

The database schema described above is verified against the Phase 5 test suite (`tests/` directory).
- Baseline execution result: **15 passed tests** in pytest suite.
- Zero schema drift or Alembic migrations introduced during Wave 1.
- Formally signed off by Agent F07 (Independent Security & Operations QA).
