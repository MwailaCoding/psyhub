# PsychHub Phase 5: Comprehensive Domain Specifications & Data Catalog

**Document Version:** 1.0  
**Baseline Reference:** `PsychHub_Phase_5_Database_Engineering_Consolidated_Baseline_v1.0.pdf`  
**Authoritative Scope:** WS01–WS10 Consolidated Engineering Baseline  
**Target Platform:** PostgreSQL 16+, SQLAlchemy 2.x, Alembic, Python 3.12+  
**Target Repository:** Standalone `database/` package for the PsychHub digital mental wellness marketplace & learning platform  

---

## 1. Executive Summary & Specification Architecture

PsychHub represents a unified, multi-tenant digital mental wellness ecosystem operating across seven tightly integrated yet strictly decoupled business domains. The system incorporates professional credentialing, digital wellness learning marketplace, clinical/wellness client engagements, concurrency-safe scheduling, multi-participant video sessions, double-entry financial accounting, isolated safeguarding workflows, and comprehensive audit and data privacy governance.

### Architectural Directives & Engineering Standards
1. **Physical Isolation & Package Independence (`R1`):**  
   The database is engineered as an autonomous top-level package (`database/`) completely decoupled from the future `backend/` web application. It encapsulates all declarative SQLAlchemy 2.x models, centralized metadata, database roles, Row-Level Security (RLS) policies, Alembic migrations, database triggers, check constraints, GiST exclusion constraints, and deterministic seed data.
2. **Identifier Standards:** Canonical use of RFC 4122 UUID primary keys (`UUID` as `uuid_generate_v4()` or SQLAlchemy `uuid_pk`) across all transactional entities. Natural or alphanumeric codes are reserved for unique references (e.g., booking references, payment codes, invoice numbers, account codes).
3. **Monetary Precision:** All monetary amounts are strictly defined as `NUMERIC(12, 2)` accompanied by an explicit ISO 4217 three-letter currency code (e.g., `KES`, `USD`). Floating-point arithmetic is strictly forbidden.
4. **Temporal Standards:** Absolute point-in-time timestamps use `TIMESTAMPTZ` (UTC). Recurring local schedule definitions utilize `TIME` coupled with an explicit IANA Timezone identifier (e.g., `Africa/Nairobi`). Time ranges for concurrency reservations employ native PostgreSQL `TSTZRANGE`.
5. **Private Binary Object Offloading:** No binary objects or raw files reside in PostgreSQL. All media assets (credential documents, private session video recordings, resources, complaint evidence, safeguarding artifacts) are offloaded to private Cloudflare R2 object storage. PostgreSQL stores cryptographic references, MIME types, file sizes, SHA-256 checksums, and lifecycle state machines.
6. **Authorization Matrix & Principle of Least Privilege:** System authentication is centralized, but role assignments are many-to-many and separate from practice authorization. A user possessing the `professional` role cannot provide services, receive bookings, or publish paid courses until their credentials pass verification and receive explicit `professional_authorizations`.
7. **Append-Oriented Immutability:** Financial ledgers, published consent versions, published legal notices, and audit event logs are strictly append-only. State alterations are achieved via explicit transition records or compensating reversing transactions.

---

## 2. Exhaustive Domain Specifications & Entity Catalog

### Domain 1: Identity & Access Management
Authoritative Owner: `Identity & Access`  
Scope: Central authentication, user accounts, profiles, granular role-based access control (RBAC), multi-session tracking, email verification, password resets, and security events.

#### Entity Specifications
1. `users`
   - **Description:** Central identity representing a natural person.
   - **Columns:**
     - `id`: UUID (PK, default `gen_random_uuid()`)
     - `email`: VARCHAR(255) (NOT NULL, UNIQUE, normalized lower-case)
     - `password_hash`: VARCHAR(255) (NOT NULL, Argon2id hash representation)
     - `account_status`: VARCHAR(32) (NOT NULL, Enum: `pending_verification`, `active`, `suspended`, `deactivated`)
     - `email_verified`: BOOLEAN (NOT NULL, default `FALSE`)
     - `phone_number`: VARCHAR(32) (NULLABLE, normalized E.164)
     - `phone_verified`: BOOLEAN (NOT NULL, default `FALSE`)
     - `failed_login_attempts`: INTEGER (NOT NULL, default 0)
     - `locked_until`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `updated_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
   - **Constraints & Indexes:**
     - Unique case-insensitive index on `lower(email)`
     - Check constraint: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`

2. `user_profiles`
   - **Description:** User biographical, demographic, and locale metadata.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, UNIQUE, FK -> `users.id` ON DELETE CASCADE)
     - `first_name`: VARCHAR(100) (NOT NULL)
     - `last_name`: VARCHAR(100) (NOT NULL)
     - `display_name`: VARCHAR(100) (NULLABLE)
     - `date_of_birth`: DATE (NULLABLE, enforces audience age 13+)
     - `age_bracket`: VARCHAR(16) (NULLABLE, Enum: `youth_13_17`, `adult_18_plus`)
     - `timezone`: VARCHAR(64) (NOT NULL, default `'Africa/Nairobi'`)
     - `locale`: VARCHAR(10) (NOT NULL, default `'en'`)
     - `avatar_storage_ref`: VARCHAR(512) (NULLABLE, reference to Cloudflare R2 key)
     - `bio`: TEXT (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

3. `roles`
   - **Description:** System role catalog.
   - **Columns:**
     - `id`: UUID (PK)
     - `name`: VARCHAR(64) (NOT NULL, UNIQUE, e.g., `client`, `professional`, `administrator`, `support`, `moderator`, `safeguarding_officer`, `auditor`)
     - `description`: TEXT (NOT NULL)
     - `is_system_role`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

4. `permissions`
   - **Description:** Granular operation entitlements.
   - **Columns:**
     - `id`: UUID (PK)
     - `key`: VARCHAR(100) (NOT NULL, UNIQUE, e.g., `programme:publish`, `booking:create`, `safeguarding:manage`, `audit:read`)
     - `description`: TEXT (NOT NULL)
     - `domain`: VARCHAR(64) (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

5. `user_roles`
   - **Description:** Many-to-many role binding per user.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `role_id`: UUID (NOT NULL, FK -> `roles.id` ON DELETE CASCADE)
     - `assigned_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `assigned_by_user_id`: UUID (NULLABLE, FK -> `users.id`)
   - **Constraints:** UNIQUE(`user_id`, `role_id`)

6. `role_permissions`
   - **Description:** Role to permission mapping.
   - **Columns:**
     - `id`: UUID (PK)
     - `role_id`: UUID (NOT NULL, FK -> `roles.id` ON DELETE CASCADE)
     - `permission_id`: UUID (NOT NULL, FK -> `permissions.id` ON DELETE CASCADE)
     - `granted_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
   - **Constraints:** UNIQUE(`role_id`, `permission_id`)

7. `auth_sessions`
   - **Description:** Server-managed active authentication sessions.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `session_token_hash`: VARCHAR(255) (NOT NULL, UNIQUE, cryptographically hashed token)
     - `ip_address`: INET (NOT NULL)
     - `user_agent`: TEXT (NULLABLE)
     - `expires_at`: TIMESTAMPTZ (NOT NULL)
     - `is_revoked`: BOOLEAN (NOT NULL, default `FALSE`)
     - `revoked_at`: TIMESTAMPTZ (NULLABLE)
     - `revocation_reason`: VARCHAR(128) (NULLABLE)
     - `last_activity_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

8. `email_verifications`
   - **Description:** Single-use email verification tokens.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `email`: VARCHAR(255) (NOT NULL)
     - `token_hash`: VARCHAR(255) (NOT NULL, UNIQUE)
     - `expires_at`: TIMESTAMPTZ (NOT NULL)
     - `is_used`: BOOLEAN (NOT NULL, default `FALSE`)
     - `used_at`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

9. `pending_email_changes`
   - **Description:** Safe email transition buffer with verification requirements.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `old_email`: VARCHAR(255) (NOT NULL)
     - `new_email`: VARCHAR(255) (NOT NULL)
     - `token_hash`: VARCHAR(255) (NOT NULL, UNIQUE)
     - `expires_at`: TIMESTAMPTZ (NOT NULL)
     - `is_verified`: BOOLEAN (NOT NULL, default `FALSE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

10. `password_resets`
    - **Description:** Cryptographically hashed single-use password reset tokens.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
      - `token_hash`: VARCHAR(255) (NOT NULL, UNIQUE)
      - `expires_at`: TIMESTAMPTZ (NOT NULL)
      - `is_used`: BOOLEAN (NOT NULL, default `FALSE`)
      - `used_at`: TIMESTAMPTZ (NULLABLE)
      - `ip_address`: INET (NOT NULL)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

11. `account_status_history`
    - **Description:** Immutable lifecycle transition audit for user accounts.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NOT NULL)
      - `changed_by_user_id`: UUID (NULLABLE, FK -> `users.id`)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

12. `security_events`
    - **Description:** Security telemetry logging.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NULLABLE, FK -> `users.id` ON DELETE SET NULL)
      - `event_type`: VARCHAR(64) (NOT NULL, e.g., `login_success`, `login_failure`, `mfa_prompt`, `password_changed`, `token_revoked`)
      - `ip_address`: INET (NOT NULL)
      - `user_agent`: TEXT (NULLABLE)
      - `details`: JSONB (NOT NULL, default `'{}'::jsonb`)
      - `occurred_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

---

### Domain 2: Professional Management
Authoritative Owner: `Professional Management`  
Scope: Professional onboarding applications, review lifecycles, qualifications, board licenses/credentials, verification evidence in private R2, practice authorization management, clinical specialties, and professional service catalogs.

#### Entity Specifications
1. `professional_categories`
   - **Description:** Statutory and operational categories of mental health and wellness practitioners.
   - **Columns:**
     - `id`: UUID (PK)
     - `code`: VARCHAR(64) (NOT NULL, UNIQUE, e.g., `counsellor`, `psychologist`, `clinical_officer`, `medical_practitioner`, `nurse`, `wellness_educator`)
     - `name`: VARCHAR(128) (NOT NULL)
     - `description`: TEXT (NOT NULL)
     - `requires_licensing`: BOOLEAN (NOT NULL, default `TRUE`)
     - `regulatory_body`: VARCHAR(255) (NULLABLE, e.g., `Kenya Counselling and Psychological Association`)
     - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

2. `professional_applications`
   - **Description:** Prospective practitioner application for marketplace vetting.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `category_id`: UUID (NOT NULL, FK -> `professional_categories.id`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `draft`, `submitted`, `under_review`, `info_requested`, `approved`, `rejected`)
     - `personal_statement`: TEXT (NULLABLE)
     - `years_of_experience`: INTEGER (NOT NULL, default 0)
     - `submitted_at`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

3. `application_reviews`
   - **Description:** Formal administrative vetting assessment.
   - **Columns:**
     - `id`: UUID (PK)
     - `application_id`: UUID (NOT NULL, FK -> `professional_applications.id` ON DELETE CASCADE)
     - `reviewer_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `review_status`: VARCHAR(32) (NOT NULL, Enum: `in_progress`, `approved`, `rejected`, `info_requested`)
     - `notes`: TEXT (NOT NULL)
     - `decision_reason`: TEXT (NULLABLE)
     - `reviewed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

4. `professional_profiles`
   - **Description:** Public and client-facing practitioner identity.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, UNIQUE, FK -> `users.id` ON DELETE CASCADE)
     - `professional_title`: VARCHAR(128) (NOT NULL, e.g., `Licensed Clinical Psychologist`)
     - `headline`: VARCHAR(255) (NULLABLE)
     - `bio`: TEXT (NOT NULL)
     - `consultation_duration_minutes`: INTEGER (NOT NULL, default 60)
     - `default_hourly_rate`: NUMERIC(12, 2) (NOT NULL)
     - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
     - `languages_spoken`: JSONB (NOT NULL, default `'["English"]'::jsonb`)
     - `is_published`: BOOLEAN (NOT NULL, default `FALSE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

5. `profile_history`
   - **Description:** Audit snapshot of practitioner profile updates.
   - **Columns:**
     - `id`: UUID (PK)
     - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
     - `snapshot`: JSONB (NOT NULL)
     - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `reason`: TEXT (NULLABLE)
     - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

6. `professional_qualifications`
   - **Description:** Academic credentials and degrees.
   - **Columns:**
     - `id`: UUID (PK)
     - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
     - `degree_title`: VARCHAR(255) (NOT NULL)
     - `institution`: VARCHAR(255) (NOT NULL)
     - `field_of_study`: VARCHAR(255) (NOT NULL)
     - `graduation_year`: INTEGER (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

7. `professional_credentials`
   - **Description:** Official regulatory licenses and registrations.
   - **Columns:**
     - `id`: UUID (PK)
     - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
     - `credential_type`: VARCHAR(64) (NOT NULL, e.g., `license`, `board_certification`, `registration`)
     - `issuing_authority`: VARCHAR(255) (NOT NULL)
     - `credential_number`: VARCHAR(128) (NOT NULL)
     - `issue_date`: DATE (NOT NULL)
     - `expiry_date`: DATE (NOT NULL)
     - `verification_status`: VARCHAR(32) (NOT NULL, Enum: `unverified`, `pending_verification`, `verified`, `expired`, `rejected`, `revoked`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

8. `credential_documents`
   - **Description:** Private evidence documents stored in Cloudflare R2 supporting credentials.
   - **Columns:**
     - `id`: UUID (PK)
     - `credential_id`: UUID (NOT NULL, FK -> `professional_credentials.id` ON DELETE CASCADE)
     - `storage_ref`: VARCHAR(512) (NOT NULL, private R2 object key)
     - `file_name`: VARCHAR(255) (NOT NULL)
     - `file_size_bytes`: BIGINT (NOT NULL)
     - `mime_type`: VARCHAR(100) (NOT NULL)
     - `sha256_checksum`: VARCHAR(64) (NOT NULL)
     - `uploaded_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

9. `credential_verifications`
   - **Description:** Regulatory body verification records.
   - **Columns:**
     - `id`: UUID (PK)
     - `credential_id`: UUID (NOT NULL, FK -> `professional_credentials.id` ON DELETE CASCADE)
     - `verified_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `verification_method`: VARCHAR(64) (NOT NULL, e.g., `registry_lookup`, `direct_inquiry`, `certified_copy`)
     - `verification_status`: VARCHAR(32) (NOT NULL, Enum: `verified`, `failed`)
     - `notes`: TEXT (NOT NULL)
     - `verified_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `recheck_required_at`: DATE (NULLABLE)

10. `professional_authorizations`
    - **Description:** Authoritative active practice authorization state on the platform.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, UNIQUE, FK -> `professional_profiles.id` ON DELETE CASCADE)
      - `authorization_status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `authorized`, `suspended`, `restricted`, `revoked`, `expired`)
      - `authorized_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `authorized_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
      - `expires_at`: TIMESTAMPTZ (NOT NULL)
      - `restrictions`: TEXT (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

11. `authorization_history`
    - **Description:** Audit trail for changes to professional authorization.
    - **Columns:**
      - `id`: UUID (PK)
      - `authorization_id`: UUID (NOT NULL, FK -> `professional_authorizations.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NOT NULL)
      - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

12. `specialties`
    - **Description:** Normalized mental health and wellness focus areas.
    - **Columns:**
      - `id`: UUID (PK)
      - `code`: VARCHAR(64) (NOT NULL, UNIQUE, e.g., `trauma_ptsd`, `anxiety_disorders`, `depression`, `cbt`, `family_therapy`)
      - `name`: VARCHAR(128) (NOT NULL)
      - `description`: TEXT (NULLABLE)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)

13. `professional_specialties`
    - **Description:** Association between professionals and their validated specialties.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
      - `specialty_id`: UUID (NOT NULL, FK -> `specialties.id` ON DELETE CASCADE)
      - `is_primary`: BOOLEAN (NOT NULL, default `FALSE`)
    - **Constraints:** UNIQUE(`professional_profile_id`, `specialty_id`)

14. `professional_services`
    - **Description:** Bookable wellness service offerings configured by professionals.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
      - `title`: VARCHAR(255) (NOT NULL)
      - `description`: TEXT (NOT NULL)
      - `service_type`: VARCHAR(32) (NOT NULL, Enum: `individual_therapy`, `couples_therapy`, `group_session`, `wellness_consultation`)
      - `duration_minutes`: INTEGER (NOT NULL, Check: `duration_minutes > 0`)
      - `price`: NUMERIC(12, 2) (NOT NULL, Check: `price >= 0`)
      - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

---

### Domain 3: Marketplace & Learning
Authoritative Owner: `Marketplace & Learning`  
Scope: Mental wellness programmes, hierarchical curriculum (modules, lessons, resources), resource attachment validation, pricing & publication history, enrolments, learner progress tracking, and referral attribution.

#### Entity Specifications
1. `programme_categories`
   - **Description:** Subject taxonomy for learning programmes.
   - **Columns:**
     - `id`: UUID (PK)
     - `slug`: VARCHAR(100) (NOT NULL, UNIQUE)
     - `name`: VARCHAR(128) (NOT NULL)
     - `description`: TEXT (NULLABLE)
     - `display_order`: INTEGER (NOT NULL, default 0)
     - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)

2. `programmes`
   - **Description:** Top-level educational course product.
   - **Columns:**
     - `id`: UUID (PK)
     - `creator_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
     - `slug`: VARCHAR(255) (NOT NULL, UNIQUE)
     - `title`: VARCHAR(255) (NOT NULL)
     - `summary`: TEXT (NOT NULL)
     - `description`: TEXT (NOT NULL)
     - `pricing_type`: VARCHAR(16) (NOT NULL, Enum: `free`, `paid`)
     - `price`: NUMERIC(12, 2) (NOT NULL, default 0.00, Check: `price >= 0`)
     - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
     - `difficulty_level`: VARCHAR(32) (NOT NULL, Enum: `beginner`, `intermediate`, `advanced`, `all_levels`)
     - `cover_image_storage_ref`: VARCHAR(512) (NULLABLE)
     - `promotional_video_storage_ref`: VARCHAR(512) (NULLABLE)
     - `publication_status`: VARCHAR(32) (NOT NULL, Enum: `draft`, `published`, `archived`, `suspended`)
     - `published_at`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

3. `programme_category_links`
   - **Description:** Many-to-many relationship linking programmes to categories.
   - **Columns:**
     - `id`: UUID (PK)
     - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
     - `category_id`: UUID (NOT NULL, FK -> `programme_categories.id` ON DELETE CASCADE)
   - **Constraints:** UNIQUE(`programme_id`, `category_id`)

4. `programme_versions`
   - **Description:** Immutable content versioning to preserve progress fidelity for enrolled learners.
   - **Columns:**
     - `id`: UUID (PK)
     - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
     - `version_number`: INTEGER (NOT NULL)
     - `version_title`: VARCHAR(255) (NOT NULL)
     - `changelog`: TEXT (NULLABLE)
     - `is_current`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** UNIQUE(`programme_id`, `version_number`)

5. `modules`
   - **Description:** Chapters/sections grouping lessons.
   - **Columns:**
     - `id`: UUID (PK)
     - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
     - `programme_version_id`: UUID (NULLABLE, FK -> `programme_versions.id`)
     - `title`: VARCHAR(255) (NOT NULL)
     - `description`: TEXT (NULLABLE)
     - `display_order`: INTEGER (NOT NULL)
     - `is_published`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** UNIQUE(`programme_id`, `display_order`)

6. `lessons`
   - **Description:** Individual learning units containing educational media/text.
   - **Columns:**
     - `id`: UUID (PK)
     - `module_id`: UUID (NOT NULL, FK -> `modules.id` ON DELETE CASCADE)
     - `title`: VARCHAR(255) (NOT NULL)
     - `slug`: VARCHAR(255) (NOT NULL)
     - `content_type`: VARCHAR(32) (NOT NULL, Enum: `video`, `text`, `audio`, `interactive`)
     - `body_content`: TEXT (NULLABLE)
     - `media_storage_ref`: VARCHAR(512) (NULLABLE, Cloudflare R2 reference)
     - `duration_seconds`: INTEGER (NOT NULL, default 0)
     - `display_order`: INTEGER (NOT NULL)
     - `is_preview`: BOOLEAN (NOT NULL, default `FALSE`)
     - `is_published`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** UNIQUE(`module_id`, `display_order`)

7. `resources`
   - **Description:** Standalone educational worksheets, audio exercises, and guides.
   - **Columns:**
     - `id`: UUID (PK)
     - `title`: VARCHAR(255) (NOT NULL)
     - `description`: TEXT (NULLABLE)
     - `resource_type`: VARCHAR(32) (NOT NULL, Enum: `pdf`, `worksheet`, `audio_guide`, `link`)
     - `external_url`: VARCHAR(1024) (NULLABLE)
     - `storage_ref`: VARCHAR(512) (NULLABLE, private Cloudflare R2 key)
     - `file_size_bytes`: BIGINT (NULLABLE)
     - `mime_type`: VARCHAR(100) (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

8. `resource_attachments`
   - **Description:** Enforces polymorphic attachment of resources to the curriculum hierarchy while preserving parent tree integrity.
   - **Columns:**
     - `id`: UUID (PK)
     - `resource_id`: UUID (NOT NULL, FK -> `resources.id` ON DELETE CASCADE)
     - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
     - `attachable_type`: VARCHAR(32) (NOT NULL, Enum: `programme`, `module`, `lesson`)
     - `attachable_id`: UUID (NOT NULL)
     - `display_order`: INTEGER (NOT NULL, default 0)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** Composite index on (`attachable_type`, `attachable_id`). Integrity check ensures `programme_id` matches the attached entity's root programme.

9. `price_history`
   - **Description:** Historical tracking of programme catalog prices.
   - **Columns:**
     - `id`: UUID (PK)
     - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
     - `price`: NUMERIC(12, 2) (NOT NULL)
     - `currency`: VARCHAR(3) (NOT NULL)
     - `effective_from`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `effective_to`: TIMESTAMPTZ (NULLABLE)
     - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)

10. `publication_history`
    - **Description:** Transitions of publication states.
    - **Columns:**
      - `id`: UUID (PK)
      - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NULLABLE)
      - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

11. `enrolments`
    - **Description:** Student registration into a learning programme.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
      - `programme_id`: UUID (NOT NULL, FK -> `programmes.id` ON DELETE CASCADE)
      - `programme_version_id`: UUID (NULLABLE, FK -> `programme_versions.id`)
      - `enrolment_type`: VARCHAR(16) (NOT NULL, Enum: `free`, `paid`, `referral`, `gift`)
      - `payment_allocation_id`: UUID (NULLABLE, FK -> `payment_allocations.id`)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `active`, `completed`, `suspended`, `cancelled`)
      - `enrolled_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)
      - `access_expires_at`: TIMESTAMPTZ (NULLABLE)
    - **Constraints:** UNIQUE(`user_id`, `programme_id`, `status`) WHERE `status = 'active'`

12. `programme_progress`
    - **Description:** Aggregated completion tracking per enrolment.
    - **Columns:**
      - `id`: UUID (PK)
      - `enrolment_id`: UUID (NOT NULL, UNIQUE, FK -> `enrolments.id` ON DELETE CASCADE)
      - `completed_lessons_count`: INTEGER (NOT NULL, default 0)
      - `total_lessons_count`: INTEGER (NOT NULL, default 0)
      - `progress_percentage`: NUMERIC(5, 2) (NOT NULL, default 0.00, Check: `progress_percentage >= 0.00 AND progress_percentage <= 100.00`)
      - `is_completed`: BOOLEAN (NOT NULL, default `FALSE`)
      - `last_accessed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)

13. `module_progress`
    - **Description:** Completion tracking per module.
    - **Columns:**
      - `id`: UUID (PK)
      - `enrolment_id`: UUID (NOT NULL, FK -> `enrolments.id` ON DELETE CASCADE)
      - `module_id`: UUID (NOT NULL, FK -> `modules.id` ON DELETE CASCADE)
      - `completed_lessons_count`: INTEGER (NOT NULL, default 0)
      - `total_lessons_count`: INTEGER (NOT NULL, default 0)
      - `is_completed`: BOOLEAN (NOT NULL, default `FALSE`)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)
    - **Constraints:** UNIQUE(`enrolment_id`, `module_id`)

14. `lesson_progress`
    - **Description:** Granular progress per lesson.
    - **Columns:**
      - `id`: UUID (PK)
      - `enrolment_id`: UUID (NOT NULL, FK -> `enrolments.id` ON DELETE CASCADE)
      - `lesson_id`: UUID (NOT NULL, FK -> `lessons.id` ON DELETE CASCADE)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `not_started`, `in_progress`, `completed`)
      - `progress_seconds`: INTEGER (NOT NULL, default 0)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)
      - `last_accessed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
    - **Constraints:** UNIQUE(`enrolment_id`, `lesson_id`)

15. `referral_attributions`
    - **Description:** Tracks marketing and practitioner attribution for enrolments.
    - **Columns:**
      - `id`: UUID (PK)
      - `enrolment_id`: UUID (NOT NULL, UNIQUE, FK -> `enrolments.id` ON DELETE CASCADE)
      - `referrer_user_id`: UUID (NULLABLE, FK -> `users.id`)
      - `referral_code`: VARCHAR(64) (NOT NULL)
      - `campaign`: VARCHAR(128) (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

---

### Domain 4: Engagement, Booking & Sessions
Authoritative Owners: `Client Engagements` and `Booking & Sessions`  
Scope: Client-professional relationships, structured intake instruments, multi-category consent management, availability rules/exceptions, concurrency-safe reservations (`tstzrange` GiST exclusions), session delivery, Jitsi video rooms, and pre-recording consent verification.

#### Part 4A: Client Engagements & Consent Entities
1. `client_professional_relationships`
   - **Description:** Authorized therapeutic or wellness engagement between client and practitioner.
   - **Columns:**
     - `id`: UUID (PK)
     - `client_user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE RESTRICT)
     - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE RESTRICT)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `active`, `paused`, `terminated`, `completed`)
     - `established_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `terminated_at`: TIMESTAMPTZ (NULLABLE)
     - `terms_reference`: VARCHAR(128) (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** UNIQUE(`client_user_id`, `professional_profile_id`) WHERE `status = 'active'`

2. `intake_forms`
   - **Description:** Template definitions for clinical and wellness intake questionnaires.
   - **Columns:**
     - `id`: UUID (PK)
     - `professional_profile_id`: UUID (NULLABLE, FK -> `professional_profiles.id`, NULL indicates platform default)
     - `title`: VARCHAR(255) (NOT NULL)
     - `description`: TEXT (NULLABLE)
     - `version`: INTEGER (NOT NULL, default 1)
     - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
   - **Constraints:** UNIQUE(`professional_profile_id`, `title`, `version`)

3. `intake_questions`
   - **Description:** Questions comprising an intake form.
   - **Columns:**
     - `id`: UUID (PK)
     - `intake_form_id`: UUID (NOT NULL, FK -> `intake_forms.id` ON DELETE CASCADE)
     - `question_key`: VARCHAR(64) (NOT NULL)
     - `question_text`: TEXT (NOT NULL)
     - `question_type`: VARCHAR(32) (NOT NULL, Enum: `text`, `textarea`, `single_choice`, `multiple_choice`, `scale`, `boolean`)
     - `options`: JSONB (NOT NULL, default `'[]'::jsonb`)
     - `is_required`: BOOLEAN (NOT NULL, default `TRUE`)
     - `display_order`: INTEGER (NOT NULL)
   - **Constraints:** UNIQUE(`intake_form_id`, `question_key`), UNIQUE(`intake_form_id`, `display_order`)

4. `intake_submissions`
   - **Description:** Form submission header; immutable version snapshot.
   - **Columns:**
     - `id`: UUID (PK)
     - `intake_form_id`: UUID (NOT NULL, FK -> `intake_forms.id`)
     - `client_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `relationship_id`: UUID (NULLABLE, FK -> `client_professional_relationships.id`)
     - `submission_status`: VARCHAR(32) (NOT NULL, Enum: `submitted`, `reviewed`)
     - `submitted_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `reviewed_at`: TIMESTAMPTZ (NULLABLE)
     - `reviewed_by_user_id`: UUID (NULLABLE, FK -> `users.id`)

5. `intake_responses`
   - **Description:** Highly confidential client answers (RLS enforced).
   - **Columns:**
     - `id`: UUID (PK)
     - `submission_id`: UUID (NOT NULL, FK -> `intake_submissions.id` ON DELETE CASCADE)
     - `question_id`: UUID (NOT NULL, FK -> `intake_questions.id`)
     - `response_value`: TEXT (NOT NULL)
     - `structured_response`: JSONB (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
   - **Constraints:** UNIQUE(`submission_id`, `question_id`)

6. `consent_types`
   - **Description:** Taxonomy of legal and clinical consent agreements.
   - **Columns:**
     - `id`: UUID (PK)
     - `code`: VARCHAR(64) (NOT NULL, UNIQUE, Enum: `service_participation`, `privacy_acknowledgement`, `session_participation`, `recording_consent`, `recording_access_download`)
     - `name`: VARCHAR(128) (NOT NULL)
     - `description`: TEXT (NOT NULL)
     - `is_mandatory`: BOOLEAN (NOT NULL, default `TRUE`)

7. `consent_versions`
   - **Description:** Immutable legal text versions of consent forms.
   - **Columns:**
     - `id`: UUID (PK)
     - `consent_type_id`: UUID (NOT NULL, FK -> `consent_types.id`)
     - `version_number`: VARCHAR(32) (NOT NULL)
     - `title`: VARCHAR(255) (NOT NULL)
     - `content_text`: TEXT (NOT NULL)
     - `effective_from`: TIMESTAMPTZ (NOT NULL)
     - `effective_to`: TIMESTAMPTZ (NULLABLE)
     - `is_published`: BOOLEAN (NOT NULL, default `FALSE`)
   - **Constraints:** UNIQUE(`consent_type_id`, `version_number`)

8. `consent_records`
   - **Description:** Client decision log. Preserves audit history upon withdrawal.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `consent_version_id`: UUID (NOT NULL, FK -> `consent_versions.id`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `granted`, `declined`, `withdrawn`)
     - `granted_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `withdrawn_at`: TIMESTAMPTZ (NULLABLE)
     - `ip_address`: INET (NOT NULL)
     - `user_agent`: TEXT (NULLABLE)
     - `metadata_snapshot`: JSONB (NOT NULL, default `'{}'::jsonb`)

9. `client_objectives`
   - **Description:** Client wellness goals and treatment focus areas.
   - **Columns:**
     - `id`: UUID (PK)
     - `relationship_id`: UUID (NOT NULL, FK -> `client_professional_relationships.id` ON DELETE CASCADE)
     - `client_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `title`: VARCHAR(255) (NOT NULL)
     - `description`: TEXT (NULLABLE)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `active`, `in_progress`, `achieved`, `discontinued`)
     - `target_date`: DATE (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

10. `follow_up_activities`
    - **Description:** Assigned homework exercises, journaling, and practice activities.
    - **Columns:**
      - `id`: UUID (PK)
      - `relationship_id`: UUID (NOT NULL, FK -> `client_professional_relationships.id` ON DELETE CASCADE)
      - `session_id`: UUID (NULLABLE, FK -> `sessions.id`)
      - `title`: VARCHAR(255) (NOT NULL)
      - `description`: TEXT (NOT NULL)
      - `due_date`: DATE (NULLABLE)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `completed`, `reviewed`)
      - `assigned_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)

11. `shared_resources`
    - **Description:** Educational materials shared between practitioner and client.
    - **Columns:**
      - `id`: UUID (PK)
      - `relationship_id`: UUID (NOT NULL, FK -> `client_professional_relationships.id` ON DELETE CASCADE)
      - `resource_id`: UUID (NOT NULL, FK -> `resources.id`)
      - `shared_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `message`: TEXT (NULLABLE)
      - `shared_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

12. `engagement_events`
    - **Description:** Chronological lifecycle events within a relationship.
    - **Columns:**
      - `id`: UUID (PK)
      - `relationship_id`: UUID (NOT NULL, FK -> `client_professional_relationships.id` ON DELETE CASCADE)
      - `event_type`: VARCHAR(64) (NOT NULL)
      - `description`: TEXT (NOT NULL)
      - `actor_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

13. `session_summaries`
    - **Description:** High-level non-diagnostic consultation summary (non-EHR).
    - **Columns:**
      - `id`: UUID (PK)
      - `session_id`: UUID (NOT NULL, UNIQUE, FK -> `sessions.id` ON DELETE CASCADE)
      - `summary_text`: TEXT (NOT NULL)
      - `client_visible`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

#### Part 4B: Booking, Scheduling & Session Delivery Entities
14. `availability_rules`
    - **Description:** Weekly recurring schedule patterns configured by practitioners.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
      - `day_of_week`: INTEGER (NOT NULL, Check: `day_of_week BETWEEN 0 AND 6`, 0=Sunday or 0=Monday per standard)
      - `start_time`: TIME (NOT NULL)
      - `end_time`: TIME (NOT NULL, Check: `end_time > start_time`)
      - `timezone`: VARCHAR(64) (NOT NULL, default `'Africa/Nairobi'`)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

15. `availability_exceptions`
    - **Description:** Specific overrides (vacation, leaves, non-standard working blocks).
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id` ON DELETE CASCADE)
      - `exception_type`: VARCHAR(32) (NOT NULL, Enum: `unavailable`, `custom_hours`)
      - `start_datetime`: TIMESTAMPTZ (NOT NULL)
      - `end_datetime`: TIMESTAMPTZ (NOT NULL, Check: `end_datetime > start_datetime`)
      - `reason`: TEXT (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

16. `slot_reservations`
    - **Description:** Concurrency-safe slot lock holding a schedule window during checkout.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
      - `client_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `service_id`: UUID (NOT NULL, FK -> `professional_services.id`)
      - `reserved_range`: TSTZRANGE (NOT NULL)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `reserved`, `confirmed`, `released`, `expired`)
      - `expires_at`: TIMESTAMPTZ (NOT NULL)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
    - **Critical Exclusion Constraint:**
      - `EXCLUDE USING gist (professional_profile_id WITH =, reserved_range WITH &&) WHERE (status IN ('reserved', 'confirmed'))`  
      *(Requires `btree_gist` extension).*

17. `bookings`
    - **Description:** Formal confirmed appointment preserving price and currency snapshots.
    - **Columns:**
      - `id`: UUID (PK)
      - `booking_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
      - `client_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
      - `service_id`: UUID (NOT NULL, FK -> `professional_services.id`)
      - `slot_reservation_id`: UUID (NULLABLE, UNIQUE, FK -> `slot_reservations.id`)
      - `time_range`: TSTZRANGE (NOT NULL)
      - `price_snapshot`: NUMERIC(12, 2) (NOT NULL)
      - `currency_snapshot`: VARCHAR(3) (NOT NULL)
      - `booking_type`: VARCHAR(32) (NOT NULL, Enum: `direct_booking`, `request_booking`)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `pending_approval`, `confirmed`, `in_session`, `completed`, `cancelled_by_client`, `cancelled_by_professional`, `no_show`, `rescheduled`)
      - `cancellation_reason`: TEXT (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

18. `booking_status_history`
    - **Description:** Explicit state transition audit for bookings.
    - **Columns:**
      - `id`: UUID (PK)
      - `booking_id`: UUID (NOT NULL, FK -> `bookings.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NULLABLE)
      - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

19. `booking_alternatives`
    - **Description:** Suggested alternative times when a request booking cannot be fulfilled.
    - **Columns:**
      - `id`: UUID (PK)
      - `booking_id`: UUID (NOT NULL, FK -> `bookings.id` ON DELETE CASCADE)
      - `proposed_range`: TSTZRANGE (NOT NULL)
      - `proposed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `accepted`, `declined`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

20. `sessions`
    - **Description:** Clinical/wellness delivery session corresponding to a confirmed booking.
    - **Columns:**
      - `id`: UUID (PK)
      - `booking_id`: UUID (NOT NULL, UNIQUE, FK -> `bookings.id`)
      - `professional_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `client_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `session_status`: VARCHAR(32) (NOT NULL, Enum: `scheduled`, `started`, `ended`, `completed`, `missed`, `abandoned`)
      - `actual_start`: TIMESTAMPTZ (NULLABLE)
      - `actual_end`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

21. `session_history`
    - **Description:** Session execution lifecycle states.
    - **Columns:**
      - `id`: UUID (PK)
      - `session_id`: UUID (NOT NULL, FK -> `sessions.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `reason`: TEXT (NULLABLE)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

22. `video_meetings`
    - **Description:** Self-hosted Jitsi Meet room records.
    - **Columns:**
      - `id`: UUID (PK)
      - `session_id`: UUID (NOT NULL, FK -> `sessions.id` ON DELETE CASCADE)
      - `room_name`: VARCHAR(255) (NOT NULL, UNIQUE)
      - `meeting_provider`: VARCHAR(32) (NOT NULL, default `'jitsi'`)
      - `meeting_status`: VARCHAR(32) (NOT NULL, Enum: `created`, `in_progress`, `ended`, `failed`)
      - `started_at`: TIMESTAMPTZ (NULLABLE)
      - `ended_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

23. `meeting_participants`
    - **Description:** Participant attendance and room connection logs.
    - **Columns:**
      - `id`: UUID (PK)
      - `video_meeting_id`: UUID (NOT NULL, FK -> `video_meetings.id` ON DELETE CASCADE)
      - `user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `participant_role`: VARCHAR(32) (NOT NULL, Enum: `host`, `participant`)
      - `joined_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
      - `left_at`: TIMESTAMPTZ (NULLABLE)

24. `recording_consents`
    - **Description:** Pre-requisite meeting-level recording consent captured before recording creation.
    - **Columns:**
      - `id`: UUID (PK)
      - `session_id`: UUID (NOT NULL, FK -> `sessions.id` ON DELETE CASCADE)
      - `video_meeting_id`: UUID (NULLABLE, FK -> `video_meetings.id`)
      - `user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `consent_record_id`: UUID (NOT NULL, FK -> `consent_records.id`)
      - `decision`: VARCHAR(16) (NOT NULL, Enum: `granted`, `denied`)
      - `captured_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
    - **Constraints:** UNIQUE(`session_id`, `user_id`)

25. `recordings`
    - **Description:** Metadata for Jibri recordings stored in private Cloudflare R2.
    - **Columns:**
      - `id`: UUID (PK)
      - `session_id`: UUID (NOT NULL, FK -> `sessions.id` ON DELETE CASCADE)
      - `video_meeting_id`: UUID (NULLABLE, FK -> `video_meetings.id`)
      - `recording_consent_id`: UUID (NOT NULL, FK -> `recording_consents.id`)
      - `storage_ref`: VARCHAR(512) (NOT NULL, private R2 object key)
      - `file_size_bytes`: BIGINT (NOT NULL)
      - `duration_seconds`: INTEGER (NOT NULL)
      - `mime_type`: VARCHAR(100) (NOT NULL, default `'video/mp4'`)
      - `sha256_checksum`: VARCHAR(64) (NOT NULL)
      - `recording_status`: VARCHAR(32) (NOT NULL, Enum: `recording`, `processing`, `stored`, `deleted_pending`, `deleted`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `deleted_at`: TIMESTAMPTZ (NULLABLE)

26. `recording_access_events`
    - **Description:** Auditable log of all streaming or downloading attempts for session recordings.
    - **Columns:**
      - `id`: UUID (PK)
      - `recording_id`: UUID (NOT NULL, FK -> `recordings.id` ON DELETE CASCADE)
      - `accessed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `access_type`: VARCHAR(32) (NOT NULL, Enum: `stream`, `download`)
      - `access_purpose`: TEXT (NOT NULL)
      - `ip_address`: INET (NOT NULL)
      - `user_agent`: TEXT (NULLABLE)
      - `accessed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

---

### Domain 5: Payments, Subscriptions & Financial Ledger
Authoritative Owners: `Payments & Enrolments` and `Subscriptions & Finance`  
Scope: Payment providers, raw callbacks, financial obligations, payment allocations, refund ceilings, professional subscriptions, invoices, commission rate snapshots, processing fees, net earnings, balanced double-entry ledger, batch payouts, and provider reconciliation.

#### Entity Specifications
1. `payment_providers`
   - **Description:** Payment gateway definitions (M-Pesa initially; card providers planned).
   - **Columns:**
     - `id`: UUID (PK)
     - `code`: VARCHAR(32) (NOT NULL, UNIQUE, e.g., `mpesa`, `stripe`)
     - `name`: VARCHAR(128) (NOT NULL)
     - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
     - `supported_currencies`: JSONB (NOT NULL, default `'["KES"]'::jsonb`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

2. `payments`
   - **Description:** Platform payment root record.
   - **Columns:**
     - `id`: UUID (PK)
     - `payment_reference`: VARCHAR(64) (NOT NULL, UNIQUE)
     - `provider_id`: UUID (NOT NULL, FK -> `payment_providers.id`)
     - `payer_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `amount`: NUMERIC(12, 2) (NOT NULL, Check: `amount > 0`)
     - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `initiated`, `pending`, `successful`, `failed`, `cancelled`, `refunded`, `partially_refunded`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

3. `payment_attempts`
   - **Description:** Specific gateway dispatch attempts (e.g., M-Pesa STK push).
   - **Columns:**
     - `id`: UUID (PK)
     - `payment_id`: UUID (NOT NULL, FK -> `payments.id` ON DELETE CASCADE)
     - `attempt_number`: INTEGER (NOT NULL, default 1)
     - `provider_reference`: VARCHAR(128) (NULLABLE)
     - `request_payload`: JSONB (NOT NULL, default `'{}'::jsonb`)
     - `response_payload`: JSONB (NOT NULL, default `'{}'::jsonb`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `initiated`, `pending`, `successful`, `failed`, `timeout`)
     - `error_message`: TEXT (NULLABLE)
     - `attempted_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `completed_at`: TIMESTAMPTZ (NULLABLE)

4. `provider_transactions`
   - **Description:** Verified provider-side transaction confirmations.
   - **Columns:**
     - `id`: UUID (PK)
     - `provider_id`: UUID (NOT NULL, FK -> `payment_providers.id`)
     - `provider_transaction_reference`: VARCHAR(128) (NOT NULL, UNIQUE, e.g., M-Pesa receipt number)
     - `payment_attempt_id`: UUID (NULLABLE, FK -> `payment_attempts.id`)
     - `amount`: NUMERIC(12, 2) (NOT NULL)
     - `currency`: VARCHAR(3) (NOT NULL)
     - `raw_data`: JSONB (NOT NULL)
     - `transacted_at`: TIMESTAMPTZ (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

5. `provider_events`
   - **Description:** Idempotent webhook/callback ingress log.
   - **Columns:**
     - `id`: UUID (PK)
     - `provider_id`: UUID (NOT NULL, FK -> `payment_providers.id`)
     - `event_id`: VARCHAR(128) (NOT NULL)
     - `idempotency_key`: VARCHAR(128) (NOT NULL, UNIQUE)
     - `event_type`: VARCHAR(64) (NOT NULL)
     - `payload`: JSONB (NOT NULL)
     - `processing_status`: VARCHAR(32) (NOT NULL, Enum: `received`, `processed`, `duplicate`, `failed`)
     - `error_details`: TEXT (NULLABLE)
     - `processed_at`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

6. `payment_verifications`
   - **Description:** Verification check confirming transaction authenticity.
   - **Columns:**
     - `id`: UUID (PK)
     - `payment_id`: UUID (NOT NULL, FK -> `payments.id` ON DELETE CASCADE)
     - `verification_method`: VARCHAR(64) (NOT NULL, e.g., `ipn_signature`, `c2b_validation`, `polling`)
     - `verified_amount`: NUMERIC(12, 2) (NOT NULL)
     - `verified_currency`: VARCHAR(3) (NOT NULL)
     - `is_valid`: BOOLEAN (NOT NULL)
     - `verified_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

7. `financial_obligations`
   - **Description:** Accounts receivable representing amounts due for platform services.
   - **Columns:**
     - `id`: UUID (PK)
     - `debtor_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `obligation_type`: VARCHAR(32) (NOT NULL, Enum: `programme_purchase`, `session_booking`, `professional_subscription`)
     - `target_id`: UUID (NOT NULL, ID of programme, booking, or subscription)
     - `amount_due`: NUMERIC(12, 2) (NOT NULL, Check: `amount_due > 0`)
     - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `fulfilled`, `cancelled`)
     - `due_date`: TIMESTAMPTZ (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

8. `payment_allocations`
   - **Description:** Settles obligations against verified incoming payments.
   - **Columns:**
     - `id`: UUID (PK)
     - `payment_id`: UUID (NOT NULL, FK -> `payments.id`)
     - `obligation_id`: UUID (NOT NULL, FK -> `financial_obligations.id`)
     - `allocated_amount`: NUMERIC(12, 2) (NOT NULL, Check: `allocated_amount > 0`)
     - `currency`: VARCHAR(3) (NOT NULL)
     - `allocated_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

9. `refunds`
   - **Description:** Payment reversals enforcing strict allocation ceiling.
   - **Columns:**
     - `id`: UUID (PK)
     - `refund_reference`: VARCHAR(64) (NOT NULL, UNIQUE)
     - `payment_id`: UUID (NOT NULL, FK -> `payments.id`)
     - `payment_allocation_id`: UUID (NOT NULL, FK -> `payment_allocations.id`)
     - `amount`: NUMERIC(12, 2) (NOT NULL, Check: `amount > 0`)
     - `currency`: VARCHAR(3) (NOT NULL)
     - `refund_type`: VARCHAR(16) (NOT NULL, Enum: `full`, `partial`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `requested`, `approved`, `processed`, `rejected`)
     - `reason`: TEXT (NOT NULL)
     - `requested_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `approved_by_user_id`: UUID (NULLABLE, FK -> `users.id`)
     - `provider_refund_ref`: VARCHAR(128) (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `processed_at`: TIMESTAMPTZ (NULLABLE)

10. `subscription_plans`
    - **Description:** Professional platform fee membership plans.
    - **Columns:**
      - `id`: UUID (PK)
      - `plan_code`: VARCHAR(32) (NOT NULL, UNIQUE, e.g., `pro_monthly_kes`, `pro_annual_kes`)
      - `name`: VARCHAR(128) (NOT NULL)
      - `billing_interval`: VARCHAR(16) (NOT NULL, Enum: `monthly`, `annual`)
      - `price`: NUMERIC(12, 2) (NOT NULL, e.g., 1000.00 for monthly, 10000.00 for annual)
      - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

11. `professional_subscriptions`
    - **Description:** Subscription instances for professionals.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
      - `plan_id`: UUID (NOT NULL, FK -> `subscription_plans.id`)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `trial`, `active`, `past_due`, `cancelled`, `expired`)
      - `current_period_start`: TIMESTAMPTZ (NOT NULL)
      - `current_period_end`: TIMESTAMPTZ (NOT NULL)
      - `cancel_at_period_end`: BOOLEAN (NOT NULL, default `FALSE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

12. `subscription_history`
    - **Description:** Lifecycle status audit for subscriptions.
    - **Columns:**
      - `id`: UUID (PK)
      - `subscription_id`: UUID (NOT NULL, FK -> `professional_subscriptions.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NULLABLE)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

13. `invoices`
    - **Description:** Legal billing document preserving issued prices and terms.
    - **Columns:**
      - `id`: UUID (PK)
      - `invoice_number`: VARCHAR(64) (NOT NULL, UNIQUE)
      - `user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `subscription_id`: UUID (NULLABLE, FK -> `professional_subscriptions.id`)
      - `amount`: NUMERIC(12, 2) (NOT NULL)
      - `currency`: VARCHAR(3) (NOT NULL)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `draft`, `issued`, `paid`, `void`, `overdue`)
      - `issue_date`: DATE (NOT NULL)
      - `due_date`: DATE (NOT NULL)
      - `paid_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

14. `commission_rules`
    - **Description:** Platform take-rate definitions.
    - **Columns:**
      - `id`: UUID (PK)
      - `rule_name`: VARCHAR(128) (NOT NULL)
      - `target_type`: VARCHAR(32) (NOT NULL, Enum: `programme`, `session`)
      - `percentage_rate`: NUMERIC(5, 2) (NOT NULL, default 10.00, Check: `percentage_rate >= 0 AND percentage_rate <= 100`)
      - `fixed_fee`: NUMERIC(12, 2) (NOT NULL, default 0.00)
      - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
      - `effective_from`: TIMESTAMPTZ (NOT NULL)
      - `effective_to`: TIMESTAMPTZ (NULLABLE)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)

15. `commissions`
    - **Description:** Snapshot of applied platform fee calculation.
    - **Columns:**
      - `id`: UUID (PK)
      - `rule_id`: UUID (NOT NULL, FK -> `commission_rules.id`)
      - `allocation_id`: UUID (NOT NULL, UNIQUE, FK -> `payment_allocations.id`)
      - `gross_amount`: NUMERIC(12, 2) (NOT NULL)
      - `rate_applied`: NUMERIC(5, 2) (NOT NULL)
      - `commission_amount`: NUMERIC(12, 2) (NOT NULL)
      - `currency`: VARCHAR(3) (NOT NULL)
      - `calculated_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

16. `processing_fees`
    - **Description:** External gateway interchange fees.
    - **Columns:**
      - `id`: UUID (PK)
      - `payment_id`: UUID (NOT NULL, FK -> `payments.id`)
      - `provider_id`: UUID (NOT NULL, FK -> `payment_providers.id`)
      - `fee_amount`: NUMERIC(12, 2) (NOT NULL)
      - `currency`: VARCHAR(3) (NOT NULL)
      - `calculated_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

17. `professional_earnings`
    - **Description:** Net accrued practitioner balance.
    - **Columns:**
      - `id`: UUID (PK)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
      - `source_type`: VARCHAR(32) (NOT NULL, Enum: `programme_sale`, `session_booking`)
      - `source_id`: UUID (NOT NULL)
      - `allocation_id`: UUID (NOT NULL, UNIQUE, FK -> `payment_allocations.id`)
      - `gross_amount`: NUMERIC(12, 2) (NOT NULL)
      - `platform_commission`: NUMERIC(12, 2) (NOT NULL)
      - `processing_fee`: NUMERIC(12, 2) (NOT NULL)
      - `net_earning`: NUMERIC(12, 2) (NOT NULL)
      - `currency`: VARCHAR(3) (NOT NULL)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `accrued`, `available_for_payout`, `paid_out`, `withheld`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

18. `ledger_accounts`
    - **Description:** Chart of accounts for double-entry bookkeeping.
    - **Columns:**
      - `id`: UUID (PK)
      - `account_code`: VARCHAR(64) (NOT NULL, UNIQUE, e.g., `1010_CASH_MPESA`, `2010_CLIENT_PREPAID`, `2020_PRO_EARNINGS_PAYABLE`, `4010_COMMISSION_REVENUE`, `4020_SUBSCRIPTION_REVENUE`, `5010_PAYMENT_GATEWAY_FEES`)
      - `account_name`: VARCHAR(128) (NOT NULL)
      - `account_type`: VARCHAR(32) (NOT NULL, Enum: `asset`, `liability`, `equity`, `revenue`, `expense`)
      - `normal_balance`: VARCHAR(16) (NOT NULL, Enum: `debit`, `credit`)
      - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

19. `ledger_transactions`
    - **Description:** Immutable transaction header.
    - **Columns:**
      - `id`: UUID (PK)
      - `transaction_reference`: VARCHAR(64) (NOT NULL, UNIQUE)
      - `transaction_type`: VARCHAR(32) (NOT NULL, Enum: `payment_received`, `earning_accrual`, `commission_recognition`, `payout_disbursement`, `refund_issued`, `adjustment`)
      - `source_document_type`: VARCHAR(64) (NOT NULL)
      - `source_document_id`: UUID (NOT NULL)
      - `is_posted`: BOOLEAN (NOT NULL, default `FALSE`)
      - `posted_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

20. `ledger_entries`
    - **Description:** Individual debit and credit line items.
    - **Columns:**
      - `id`: UUID (PK)
      - `transaction_id`: UUID (NOT NULL, FK -> `ledger_transactions.id` ON DELETE RESTRICT)
      - `account_id`: UUID (NOT NULL, FK -> `ledger_accounts.id` ON DELETE RESTRICT)
      - `entry_type`: VARCHAR(16) (NOT NULL, Enum: `debit`, `credit`)
      - `amount`: NUMERIC(12, 2) (NOT NULL, Check: `amount > 0`)
      - `currency`: VARCHAR(3) (NOT NULL)
      - `sequence_order`: INTEGER (NOT NULL)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
    - **Critical Invariant:**
      - For every posted `ledger_transaction`, `SUM(amount WHERE entry_type = 'debit') == SUM(amount WHERE entry_type = 'credit')` grouped by currency.

21. `payouts`
    - **Description:** Disbursement batch to professionals.
    - **Columns:**
      - `id`: UUID (PK)
      - `payout_reference`: VARCHAR(64) (NOT NULL, UNIQUE)
      - `professional_profile_id`: UUID (NOT NULL, FK -> `professional_profiles.id`)
      - `total_amount`: NUMERIC(12, 2) (NOT NULL, Check: `total_amount >= 1000.00` per KES 1,000 working minimum)
      - `currency`: VARCHAR(3) (NOT NULL, default `'KES'`)
      - `payout_provider`: VARCHAR(32) (NOT NULL, e.g., `mpesa_b2c`)
      - `provider_payout_ref`: VARCHAR(128) (NULLABLE)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `scheduled`, `processing`, `completed`, `failed`)
      - `initiated_at`: TIMESTAMPTZ (NOT NULL)
      - `completed_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

22. `payout_items`
    - **Description:** Individual earnings cleared by a payout batch.
    - **Columns:**
      - `id`: UUID (PK)
      - `payout_id`: UUID (NOT NULL, FK -> `payouts.id` ON DELETE CASCADE)
      - `earning_id`: UUID (NOT NULL, UNIQUE, FK -> `professional_earnings.id`)
      - `amount`: NUMERIC(12, 2) (NOT NULL)
      - `currency`: VARCHAR(3) (NOT NULL)

23. `payout_history`
    - **Description:** Lifecycle audit of payout dispatches.
    - **Columns:**
      - `id`: UUID (PK)
      - `payout_id`: UUID (NOT NULL, FK -> `payouts.id` ON DELETE CASCADE)
      - `old_status`: VARCHAR(32) (NOT NULL)
      - `new_status`: VARCHAR(32) (NOT NULL)
      - `reason`: TEXT (NULLABLE)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

24. `financial_adjustments`
    - **Description:** Formal accounting corrections (compensating ledger transactions).
    - **Columns:**
      - `id`: UUID (PK)
      - `ledger_transaction_id`: UUID (NOT NULL, FK -> `ledger_transactions.id`)
      - `reason`: TEXT (NOT NULL)
      - `adjusted_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `approved_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `notes`: TEXT (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

25. `reconciliation_records`
    - **Description:** Periodic reconciliation batch comparing internal ledger to external provider statements.
    - **Columns:**
      - `id`: UUID (PK)
      - `provider_id`: UUID (NOT NULL, FK -> `payment_providers.id`)
      - `period_start`: TIMESTAMPTZ (NOT NULL)
      - `period_end`: TIMESTAMPTZ (NOT NULL)
      - `total_provider_volume`: NUMERIC(12, 2) (NOT NULL)
      - `total_internal_volume`: NUMERIC(12, 2) (NOT NULL)
      - `discrepancy_amount`: NUMERIC(12, 2) (NOT NULL, default 0.00)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `balanced`, `discrepancy_detected`, `resolved`)
      - `reconciled_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

26. `reconciliation_items`
    - **Description:** Discrepancy lines identified during statement reconciliation.
    - **Columns:**
      - `id`: UUID (PK)
      - `reconciliation_id`: UUID (NOT NULL, FK -> `reconciliation_records.id` ON DELETE CASCADE)
      - `internal_payment_id`: UUID (NULLABLE, FK -> `payments.id`)
      - `provider_transaction_ref`: VARCHAR(128) (NULLABLE)
      - `amount_difference`: NUMERIC(12, 2) (NOT NULL)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `matched`, `unmatched_internal`, `unmatched_provider`, `amount_mismatch`)
      - `resolution_notes`: TEXT (NULLABLE)

---

### Domain 6: Administration, Operational Support & Communication
Authoritative Owners: `Administration & Support` and `Shared Communication`  
Scope: Support tickets, complaints, strictly isolated safeguarding cases/evidence, moderation cases/actions, platform settings, announcements, administrative audit, notification templates/versions, deliveries, retries, and communication providers.

#### Part 6A: Administration, Support & Isolated Safeguarding
1. `support_tickets`
   - **Description:** User customer service requests.
   - **Columns:**
     - `id`: UUID (PK)
     - `ticket_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `reporter_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `category`: VARCHAR(32) (NOT NULL, Enum: `general`, `billing`, `technical`, `account`)
     - `priority`: VARCHAR(16) (NOT NULL, Enum: `low`, `medium`, `high`, `urgent`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `open`, `in_progress`, `waiting_on_user`, `resolved`, `closed`)
     - `subject`: VARCHAR(255) (NOT NULL)
     - `description`: TEXT (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

2. `support_messages`
   - **Description:** Chronological ticket interaction messages.
   - **Columns:**
     - `id`: UUID (PK)
     - `ticket_id`: UUID (NOT NULL, FK -> `support_tickets.id` ON DELETE CASCADE)
     - `sender_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `is_staff_reply`: BOOLEAN (NOT NULL, default `FALSE`)
     - `message_body`: TEXT (NOT NULL)
     - `attachments`: JSONB (NOT NULL, default `'[]'::jsonb`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

3. `support_ticket_assignments`
   - **Description:** Staff assignment history for tickets.
   - **Columns:**
     - `id`: UUID (PK)
     - `ticket_id`: UUID (NOT NULL, FK -> `support_tickets.id` ON DELETE CASCADE)
     - `assigned_to_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `assigned_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `assigned_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

4. `support_ticket_history`
   - **Description:** State transitions for tickets.
   - **Columns:**
     - `id`: UUID (PK)
     - `ticket_id`: UUID (NOT NULL, FK -> `support_tickets.id` ON DELETE CASCADE)
     - `old_status`: VARCHAR(32) (NOT NULL)
     - `new_status`: VARCHAR(32) (NOT NULL)
     - `reason`: TEXT (NULLABLE)
     - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

5. `complaints`
   - **Description:** Formal client/practitioner grievance process. Distinct from support tickets.
   - **Columns:**
     - `id`: UUID (PK)
     - `complaint_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `complainant_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `respondent_user_id`: UUID (NULLABLE, FK -> `users.id`)
     - `category`: VARCHAR(32) (NOT NULL, Enum: `conduct`, `clinical_standard`, `service_delivery`, `billing`, `privacy`)
     - `severity`: VARCHAR(16) (NOT NULL, Enum: `standard`, `elevated`, `critical`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `submitted`, `under_investigation`, `review_pending`, `resolved`, `dismissed`, `escalated`)
     - `description`: TEXT (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

6. `complaint_reviews`
   - **Description:** Investigative review findings for complaints.
   - **Columns:**
     - `id`: UUID (PK)
     - `complaint_id`: UUID (NOT NULL, FK -> `complaints.id` ON DELETE CASCADE)
     - `reviewer_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `findings`: TEXT (NOT NULL)
     - `recommendations`: TEXT (NOT NULL)
     - `reviewed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

7. `complaint_evidence`
   - **Description:** Private evidence documents stored in Cloudflare R2 supporting complaints.
   - **Columns:**
     - `id`: UUID (PK)
     - `complaint_id`: UUID (NOT NULL, FK -> `complaints.id` ON DELETE CASCADE)
     - `storage_ref`: VARCHAR(512) (NOT NULL, private R2 key)
     - `file_name`: VARCHAR(255) (NOT NULL)
     - `file_size_bytes`: BIGINT (NOT NULL)
     - `mime_type`: VARCHAR(100) (NOT NULL)
     - `uploaded_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `uploaded_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

8. `safeguarding_cases`
   - **Description:** Strictly isolated cases involving imminent self-harm, minor abuse, child protection, or vulnerability.
   - **Isolation Rule:** Ordinary support and administrator roles are strictly forbidden from viewing. Accessible ONLY to explicitly assigned safeguarding officers.
   - **Columns:**
     - `id`: UUID (PK)
     - `case_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `affected_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `reporter_user_id`: UUID (NULLABLE, FK -> `users.id`)
     - `risk_level`: VARCHAR(32) (NOT NULL, Enum: `immediate_harm`, `high_risk`, `moderate_risk`, `concern`)
     - `incident_category`: VARCHAR(64) (NOT NULL, Enum: `self_harm_risk`, `suicide_risk`, `abuse_allegation`, `child_protection`, `vulnerable_adult`)
     - `summary`: TEXT (NOT NULL)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `opened`, `in_assessment`, `escalated_external`, `safety_plan_active`, `closed`)
     - `opened_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `closed_at`: TIMESTAMPTZ (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)
     - `updated_at`: TIMESTAMPTZ (NOT NULL)

9. `safeguarding_assignments`
   - **Description:** Explicit designated access authorization for safeguarding officers.
   - **Columns:**
     - `id`: UUID (PK)
     - `case_id`: UUID (NOT NULL, FK -> `safeguarding_cases.id` ON DELETE CASCADE)
     - `officer_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `assigned_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `role_in_case`: VARCHAR(32) (NOT NULL, Enum: `lead_officer`, `case_worker`, `consultant`)
     - `assigned_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
   - **Constraints:** UNIQUE(`case_id`, `officer_user_id`)

10. `safeguarding_events`
    - **Description:** Chronological intervention and external agency referral log.
    - **Columns:**
      - `id`: UUID (PK)
      - `case_id`: UUID (NOT NULL, FK -> `safeguarding_cases.id` ON DELETE CASCADE)
      - `event_type`: VARCHAR(64) (NOT NULL, Enum: `contact_attempt`, `safety_plan_update`, `emergency_referral`, `case_note`)
      - `description`: TEXT (NOT NULL)
      - `officer_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `event_time`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

11. `safeguarding_evidence`
    - **Description:** Private evidence artifacts stored in Cloudflare R2 strictly restricted to assigned safeguarding officers.
    - **Columns:**
      - `id`: UUID (PK)
      - `case_id`: UUID (NOT NULL, FK -> `safeguarding_cases.id` ON DELETE CASCADE)
      - `storage_ref`: VARCHAR(512) (NOT NULL, private R2 key)
      - `description`: TEXT (NOT NULL)
      - `mime_type`: VARCHAR(100) (NOT NULL)
      - `file_size_bytes`: BIGINT (NOT NULL)
      - `uploaded_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `uploaded_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

12. `moderation_cases`
    - **Description:** Content moderation queues for public marketplace items (programmes, reviews).
    - **Columns:**
      - `id`: UUID (PK)
      - `target_entity_type`: VARCHAR(32) (NOT NULL, Enum: `programme`, `review`, `profile`, `resource`)
      - `target_entity_id`: UUID (NOT NULL)
      - `reporter_user_id`: UUID (NULLABLE, FK -> `users.id`)
      - `reason_category`: VARCHAR(64) (NOT NULL, Enum: `inappropriate_content`, `copyright_infringement`, `misinformation`, `policy_violation`)
      - `details`: TEXT (NOT NULL)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `open`, `reviewing`, `action_taken`, `dismissed`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

13. `moderation_actions`
    - **Description:** Enforced administrative decisions (e.g., unpublishing programmes without deleting learner progress).
    - **Columns:**
      - `id`: UUID (PK)
      - `case_id`: UUID (NOT NULL, FK -> `moderation_cases.id` ON DELETE CASCADE)
      - `moderator_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `action_type`: VARCHAR(32) (NOT NULL, Enum: `unpublish_programme`, `suspend_profile`, `warn_user`, `dismiss`)
      - `reason`: TEXT (NOT NULL)
      - `action_taken_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

14. `platform_settings`
    - **Description:** Dynamic platform configuration values. (Secrets excluded).
    - **Columns:**
      - `id`: UUID (PK)
      - `setting_key`: VARCHAR(128) (NOT NULL, UNIQUE)
      - `setting_value`: JSONB (NOT NULL)
      - `value_type`: VARCHAR(32) (NOT NULL, Enum: `string`, `number`, `boolean`, `json`)
      - `description`: TEXT (NOT NULL)
      - `is_sensitive`: BOOLEAN (NOT NULL, default `FALSE`)
      - `updated_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)

15. `platform_setting_history`
    - **Description:** Full audit history of platform settings changes.
    - **Columns:**
      - `id`: UUID (PK)
      - `setting_id`: UUID (NOT NULL, FK -> `platform_settings.id` ON DELETE CASCADE)
      - `old_value`: JSONB (NOT NULL)
      - `new_value`: JSONB (NOT NULL)
      - `changed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `reason`: TEXT (NULLABLE)
      - `changed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

16. `announcements`
    - **Description:** Broadcast notices across the platform.
    - **Columns:**
      - `id`: UUID (PK)
      - `title`: VARCHAR(255) (NOT NULL)
      - `content`: TEXT (NOT NULL)
      - `target_audience`: VARCHAR(32) (NOT NULL, Enum: `all`, `clients`, `professionals`, `staff`)
      - `is_published`: BOOLEAN (NOT NULL, default `FALSE`)
      - `published_at`: TIMESTAMPTZ (NULLABLE)
      - `expires_at`: TIMESTAMPTZ (NULLABLE)
      - `created_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

17. `administrative_actions`
    - **Description:** Non-audit general administrative activity logs.
    - **Columns:**
      - `id`: UUID (PK)
      - `admin_user_id`: UUID (NOT NULL, FK -> `users.id`)
      - `action_name`: VARCHAR(128) (NOT NULL)
      - `target_entity_type`: VARCHAR(64) (NOT NULL)
      - `target_entity_id`: UUID (NOT NULL)
      - `action_details`: JSONB (NOT NULL, default `'{}'::jsonb`)
      - `ip_address`: INET (NOT NULL)
      - `performed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

#### Part 6B: Communication & Notification Dispatch
18. `communication_providers`
    - **Description:** Gateways for Email/SMS/Push delivery.
    - **Columns:**
      - `id`: UUID (PK)
      - `provider_code`: VARCHAR(32) (NOT NULL, UNIQUE, e.g., `africastalking`, `twilio`, `mailgun`, `aws_ses`)
      - `provider_type`: VARCHAR(16) (NOT NULL, Enum: `sms`, `email`, `push`)
      - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

19. `notification_templates`
    - **Description:** Logical template categories.
    - **Columns:**
      - `id`: UUID (PK)
      - `template_code`: VARCHAR(64) (NOT NULL, UNIQUE, e.g., `booking_confirmed`, `payment_receipt`, `session_reminder`)
      - `name`: VARCHAR(128) (NOT NULL)
      - `category`: VARCHAR(32) (NOT NULL, Enum: `transactional`, `security`, `marketing`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

20. `notification_template_versions`
    - **Description:** Immutable published version of template text and variables.
    - **Columns:**
      - `id`: UUID (PK)
      - `template_id`: UUID (NOT NULL, FK -> `notification_templates.id` ON DELETE CASCADE)
      - `version_number`: INTEGER (NOT NULL)
      - `channel`: VARCHAR(16) (NOT NULL, Enum: `email`, `sms`, `in_app`)
      - `subject_template`: VARCHAR(255) (NULLABLE)
      - `body_template`: TEXT (NOT NULL)
      - `required_variables`: JSONB (NOT NULL, default `'[]'::jsonb`)
      - `is_published`: BOOLEAN (NOT NULL, default `TRUE`)
      - `created_at`: TIMESTAMPTZ (NOT NULL)
    - **Constraints:** UNIQUE(`template_id`, `version_number`, `channel`)

21. `notifications`
    - **Description:** In-app and logical notifications sent to users.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
      - `template_version_id`: UUID (NULLABLE, FK -> `notification_template_versions.id`)
      - `notification_type`: VARCHAR(32) (NOT NULL, Enum: `transactional`, `security`, `system`)
      - `title`: VARCHAR(255) (NOT NULL)
      - `body`: TEXT (NOT NULL)
      - `payload`: JSONB (NOT NULL, default `'{}'::jsonb`)
      - `is_read`: BOOLEAN (NOT NULL, default `FALSE`)
      - `read_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

22. `notification_deliveries`
    - **Description:** Outbound dispatch attempts per communication channel.
    - **Columns:**
      - `id`: UUID (PK)
      - `notification_id`: UUID (NOT NULL, FK -> `notifications.id` ON DELETE CASCADE)
      - `channel`: VARCHAR(16) (NOT NULL, Enum: `email`, `sms`, `in_app`)
      - `provider_id`: UUID (NULLABLE, FK -> `communication_providers.id`)
      - `recipient_target`: VARCHAR(255) (NOT NULL, e.g., phone number or email)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `sent`, `delivered`, `failed`)
      - `sent_at`: TIMESTAMPTZ (NULLABLE)
      - `delivered_at`: TIMESTAMPTZ (NULLABLE)
      - `created_at`: TIMESTAMPTZ (NOT NULL)

23. `delivery_attempts`
    - **Description:** Channel retry history.
    - **Columns:**
      - `id`: UUID (PK)
      - `delivery_id`: UUID (NOT NULL, FK -> `notification_deliveries.id` ON DELETE CASCADE)
      - `attempt_number`: INTEGER (NOT NULL)
      - `provider_response`: JSONB (NOT NULL, default `'{}'::jsonb`)
      - `status`: VARCHAR(32) (NOT NULL, Enum: `success`, `failed`)
      - `error_message`: TEXT (NULLABLE)
      - `attempted_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

24. `notification_preferences`
    - **Description:** User channel opt-ins/opt-outs. Mandatory security notifications cannot be disabled.
    - **Columns:**
      - `id`: UUID (PK)
      - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
      - `category`: VARCHAR(32) (NOT NULL, Enum: `marketing`, `reminders`, `learning_updates`)
      - `channel`: VARCHAR(16) (NOT NULL, Enum: `email`, `sms`, `in_app`)
      - `is_enabled`: BOOLEAN (NOT NULL, default `TRUE`)
      - `updated_at`: TIMESTAMPTZ (NOT NULL)
    - **Constraints:** UNIQUE(`user_id`, `category`, `channel`)

---

### Domain 7: Audit, Privacy, Security & Data Governance
Authoritative Owner: `Shared Audit & Governance`  
Scope: Centralized append-only audit trail, sensitive access logging, immutable privacy notices, privacy acknowledgements, Data Subject Rights (DSR/GDPR/Data Protection Act), data retention lifecycle, legal holds, and security incidents.

#### Entity Specifications
1. `audit_events`
   - **Description:** Immutable, append-only centralized system audit trail.
   - **Columns:**
     - `id`: UUID (PK)
     - `event_type`: VARCHAR(64) (NOT NULL)
     - `actor_user_id`: UUID (NULLABLE, FK -> `users.id` ON DELETE SET NULL)
     - `actor_role`: VARCHAR(64) (NOT NULL)
     - `action`: VARCHAR(64) (NOT NULL)
     - `resource_type`: VARCHAR(64) (NOT NULL)
     - `resource_id`: VARCHAR(128) (NOT NULL)
     - `old_state`: JSONB (NULLABLE)
     - `new_state`: JSONB (NULLABLE)
     - `outcome`: VARCHAR(16) (NOT NULL, Enum: `success`, `failure`)
     - `correlation_id`: UUID (NOT NULL)
     - `ip_address`: INET (NOT NULL)
     - `user_agent`: TEXT (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
   - **Immutability:** Triggers/rules prohibit `UPDATE` or `DELETE` on this table.

2. `sensitive_access_events`
   - **Description:** Specialized high-security audit log capturing all access to highly sensitive records (intake forms, clinical notes, safeguarding cases, private recordings).
   - **Columns:**
     - `id`: UUID (PK)
     - `accessed_resource_type`: VARCHAR(64) (NOT NULL, Enum: `intake_response`, `safeguarding_case`, `session_recording`, `credential_document`)
     - `accessed_resource_id`: UUID (NOT NULL)
     - `accessed_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `access_reason`: TEXT (NOT NULL)
     - `ip_address`: INET (NOT NULL)
     - `user_agent`: TEXT (NULLABLE)
     - `accessed_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

3. `privacy_notice_versions`
   - **Description:** Immutable statutory privacy policy documents.
   - **Columns:**
     - `id`: UUID (PK)
     - `version_number`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `title`: VARCHAR(255) (NOT NULL)
     - `content_markdown`: TEXT (NOT NULL)
     - `effective_date`: TIMESTAMPTZ (NOT NULL)
     - `requires_explicit_reack`: BOOLEAN (NOT NULL, default `FALSE`)
     - `is_published`: BOOLEAN (NOT NULL, default `FALSE`)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

4. `privacy_acknowledgements`
   - **Description:** Explicit user assent to published privacy notices.
   - **Columns:**
     - `id`: UUID (PK)
     - `user_id`: UUID (NOT NULL, FK -> `users.id` ON DELETE CASCADE)
     - `privacy_notice_version_id`: UUID (NOT NULL, FK -> `privacy_notice_versions.id`)
     - `acknowledged_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `ip_address`: INET (NOT NULL)
     - `user_agent`: TEXT (NULLABLE)
   - **Constraints:** UNIQUE(`user_id`, `privacy_notice_version_id`)

5. `data_subject_requests`
   - **Description:** Statutory data subject rights requests (Access, Erasure, Rectification, Restriction, Portability).
   - **Columns:**
     - `id`: UUID (PK)
     - `request_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `request_type`: VARCHAR(32) (NOT NULL, Enum: `access`, `rectification`, `erasure`, `restriction`, `portability`, `objection`, `consent_withdrawal`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `received`, `under_review`, `in_progress`, `completed`, `rejected`)
     - `rejection_reason`: TEXT (NULLABLE)
     - `deadline_date`: DATE (NOT NULL)
     - `handler_user_id`: UUID (NULLABLE, FK -> `users.id`)
     - `requested_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `completed_at`: TIMESTAMPTZ (NULLABLE)

6. `data_subject_events`
   - **Description:** Chronological processing log for DSR requests.
   - **Columns:**
     - `id`: UUID (PK)
     - `request_id`: UUID (NOT NULL, FK -> `data_subject_requests.id` ON DELETE CASCADE)
     - `event_type`: VARCHAR(64) (NOT NULL)
     - `actor_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `description`: TEXT (NOT NULL)
     - `created_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)

7. `data_lifecycle_events`
   - **Description:** Data retention scheduler tracking anonymization, archival, and purging.
   - **Columns:**
     - `id`: UUID (PK)
     - `entity_type`: VARCHAR(64) (NOT NULL)
     - `entity_id`: UUID (NOT NULL)
     - `lifecycle_stage`: VARCHAR(32) (NOT NULL, Enum: `retention_eligible`, `anonymized`, `purged`, `archived`)
     - `scheduled_purge_at`: TIMESTAMPTZ (NOT NULL)
     - `processed_at`: TIMESTAMPTZ (NULLABLE)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `pending`, `completed`, `held`)
     - `hold_reason`: TEXT (NULLABLE)
     - `created_at`: TIMESTAMPTZ (NOT NULL)

8. `data_retention_holds`
   - **Description:** Legal and safeguarding holds that freeze data deletion and anonymization.
   - **Columns:**
     - `id`: UUID (PK)
     - `hold_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `hold_type`: VARCHAR(32) (NOT NULL, Enum: `legal_hold`, `safeguarding_hold`, `regulatory_investigation`, `financial_audit`)
     - `entity_type`: VARCHAR(64) (NOT NULL)
     - `entity_id`: UUID (NOT NULL)
     - `reason`: TEXT (NOT NULL)
     - `applied_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `applied_at`: TIMESTAMPTZ (NOT NULL, default `CURRENT_TIMESTAMP`)
     - `released_by_user_id`: UUID (NULLABLE, FK -> `users.id`)
     - `released_at`: TIMESTAMPTZ (NULLABLE)
     - `is_active`: BOOLEAN (NOT NULL, default `TRUE`)

9. `security_incidents`
   - **Description:** Breach and vulnerability response tracking.
   - **Columns:**
     - `id`: UUID (PK)
     - `incident_reference`: VARCHAR(32) (NOT NULL, UNIQUE)
     - `severity`: VARCHAR(16) (NOT NULL, Enum: `low`, `medium`, `high`, `critical`)
     - `incident_type`: VARCHAR(64) (NOT NULL, Enum: `unauthorized_access`, `credential_leak`, `data_breach`, `dos`)
     - `description`: TEXT (NOT NULL)
     - `reported_by_user_id`: UUID (NOT NULL, FK -> `users.id`)
     - `status`: VARCHAR(32) (NOT NULL, Enum: `detected`, `investigating`, `contained`, `resolved`, `reported_to_regulator`)
     - `report_details`: JSONB (NOT NULL, default `'{}'::jsonb`)
     - `detected_at`: TIMESTAMPTZ (NOT NULL)
     - `resolved_at`: TIMESTAMPTZ (NULLABLE)

---

## 3. Cross-Domain Integrity & Concurrency Architecture

### 3.1 Booking Concurrency & GiST Exclusion Constraints
To eliminate double-booking without race conditions, slot reservations utilize PostgreSQL native `TSTZRANGE` types and a GiST exclusion constraint backed by the `btree_gist` extension:
```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE slot_reservations
ADD CONSTRAINT exclude_overlapping_reservations
EXCLUDE USING gist (
    professional_profile_id WITH =,
    reserved_range WITH &&
)
WHERE (status IN ('reserved', 'confirmed'));
```
- **Concurrency Invariant:** No two transactions can successfully commit overlapping `reserved_range` windows for the same `professional_profile_id` while in `reserved` or `confirmed` status. Any overlapping concurrent reservation attempt immediately throws an exclusion violation (`check_violation` / `integrity_error`), guaranteeing transactional safety under high contention.
- **Expiry Lifecycle:** Reservations expire after a strict TTL (e.g., 15 minutes) and must be explicitly transitioned to `expired` or `released` to free up the availability window.

### 3.2 Idempotent Payment Callbacks & Webhook Processing
- External callbacks (e.g., M-Pesa IPN / C2B) present duplicate risks. The system mandates an `idempotency_key` unique index on `provider_events`.
- Inbound callbacks are logged within an atomic transaction. If the key exists, the callback is flagged as `duplicate` and bypassed.
- Payment allocation and entitlement activation (granting programme enrolment or confirming session bookings) are wrapped in atomic database transactions to ensure that network timeouts or worker retries never create duplicate ledger entries or double-credit entitlements.

### 3.3 Double-Entry Accounting Invariants
- Platform transactions adhere to classical double-entry balancing:
  $$\sum \text{Debit Amounts} = \sum \text{Credit Amounts} \quad \text{per Currency}$$
- Invariant enforcement: A database trigger validates that before `ledger_transactions.is_posted` is set to `TRUE`, the total debits exactly equal total credits for that transaction.
- Posted transactions are immutable; updates and deletions are rejected by triggers.
- Corrections must be issued via compensating transactions (`financial_adjustments`) with full audit links.

### 3.4 Strict Refund Ceiling
- Refunds must never exceed the original allocated amount:
  $$\sum \text{Refund Amounts for Allocation } i \le \text{Allocated Amount } i$$
- A database check / trigger verifies that any new refund request plus existing approved/processed refunds remains $\le$ `allocated_amount`.

---

## 4. Row-Level Security (RLS) & Isolation Architecture

PsychHub implements defense-in-depth security. PostgreSQL Row-Level Security (RLS) enforces client and tenant isolation on sensitive tables even if application-level checks fail.

### 4.1 Transaction-Local Context
Because SQLAlchemy utilizes connection pooling, session-level variables (`SET psychhub.current_user_id = ...`) pose leak hazards across pooled connections. PsychHub mandates **transaction-local settings**:
```sql
SET LOCAL psychhub.current_user_id = 'c0a80101-...';
SET LOCAL psychhub.current_role = 'professional';
```
`SET LOCAL` automatically resets upon transaction `COMMIT` or `ROLLBACK`, eliminating cross-request context leakage.

### 4.2 Safeguarding Isolation
Ordinary platform administrators (`administrator`, `support`) are strictly prohibited from viewing safeguarding cases.
RLS Policy on `safeguarding_cases`:
```sql
CREATE POLICY safeguarding_officer_isolation ON safeguarding_cases
FOR ALL
USING (
    EXISTS (
        SELECT 1 FROM safeguarding_assignments sa
        WHERE sa.case_id = safeguarding_cases.id
          AND sa.officer_user_id = NULLIF(current_setting('psychhub.current_user_id', true), '')::uuid
    )
);
```

### 4.3 Client Intake & Engagement Isolation
RLS Policy on `intake_responses`:
```sql
CREATE POLICY intake_client_and_assigned_pro ON intake_responses
FOR ALL
USING (
    EXISTS (
        SELECT 1 FROM intake_submissions s
        LEFT JOIN client_professional_relationships r ON s.relationship_id = r.id
        LEFT JOIN professional_profiles p ON r.professional_profile_id = p.id
        WHERE s.id = intake_responses.submission_id
          AND (
              s.client_user_id = NULLIF(current_setting('psychhub.current_user_id', true), '')::uuid
              OR p.user_id = NULLIF(current_setting('psychhub.current_user_id', true), '')::uuid
          )
    )
);
```

---

## 5. Cloudflare R2 Storage Lifecycle & Binary Reference Model

Binary files never reside directly in PostgreSQL. Cloudflare R2 private bucket keys are stored alongside metadata:
1. `credential_documents`: Professional licensing verification copies.
2. `recordings`: Video session MP4 files recorded by Jibri.
3. `resources`: Curricular PDFs, audio files, worksheets.
4. `complaint_evidence`: Complainant/respondent files.
5. `safeguarding_evidence`: High-security investigation artifacts.

### Lifecycle State Machine:
$$\text{pending\_upload} \longrightarrow \text{uploaded} \longrightarrow \text{verified} \longrightarrow \text{available} \longrightarrow \text{deletion\_pending} \longrightarrow \text{deleted}$$
- Database records and object storage operations do not share an atomic two-phase commit.
- Reconciliation background workers verify storage references against R2 bucket inventory and resolve discrepancies.
- If a legal or safeguarding hold exists in `data_retention_holds`, deletion transitions are blocked.

---

## 6. Comprehensive Features Discovered Table

The table below catalogs every discovered feature, capability, and constraint probed from the baseline specifications.

## Features Discovered
| # | Category | Feature | Description | Inputs | Outputs | Error Behavior | Discovered Via |
|---|----------|---------|-------------|--------|---------|----------------|----------------|
| 1 | Identity | Normalized Unique Email | Prevents duplicate user accounts across casing variations | Email string (e.g. `User@Test.com`) | Normalized lowercase unique index | DB Unique constraint violation | Baseline v1.0 §6 |
| 2 | Identity | Argon2id Hash Storage | Stores state-of-the-art password hash; never raw passwords | Plaintext password (auth phase) | Argon2id hash string | Password validation error | Baseline v1.0 §6 |
| 3 | Identity | Single-Use Verification Tokens | Enforces single-use expiry on email verification and password reset tokens | Token hash, User ID | Verified state / password update | Token expired or already used error | Baseline v1.0 §6 |
| 4 | Identity | Multi-Role Separation | Decouples RBAC role assignment from professional practice authorization | User ID, Role ID | `user_roles` association | Unauthorized if attempting pro actions without auth | Baseline v1.0 §6 |
| 5 | Identity | Audited Account Lifecycle | Tracks all account status changes with reason and actor | Status transition enum, actor UUID | `account_status_history` record | Invalid status enum error | Baseline v1.0 §6 |
| 6 | Professional | Category-Based Licensing Matrix | Governs professional application requirements per statutory tier | Category code, licensing flags | Category record | Category not found error | Baseline v1.0 §7 |
| 7 | Professional | Credential Verification Lifecycle | Requires document inspection & board check before professional authorization | Credential ID, verified by, method | Verified status | Rejection or recheck flag | Baseline v1.0 §7 |
| 8 | Professional | Practice Authorization Expiry | Enforces validity windows on practitioner practice permissions | Expiration timestamp | `professional_authorizations` | Blocks session booking when expired | Baseline v1.0 §7 |
| 9 | Professional | Decoupled Credential Suspension | Expired credentials restrict professional activity without deleting user account | Credential expiry trigger | Authorization status `suspended`/`expired` | Account remains active for client learning | Baseline v1.0 §7 |
| 10 | Learning | Curriculum Hierarchy Integrity | Strict Programme -> Module -> Lesson tree with order constraints | Programme ID, Module ID, display order | Ordered curriculum tree | Duplicate display order constraint error | Baseline v1.0 §7 |
| 11 | Learning | Resource Parent Consistency | Enforces that resource attachments match the root programme hierarchy | Resource ID, Attachable type & ID, Programme ID | `resource_attachments` link | Hierarchy mismatch validation failure | Baseline v1.0 §7 |
| 12 | Learning | Post-Publication Moderation | Direct publishing by verified practitioners; admin moderation post-publication | Publish action | Published state | Moderation action unpublishes if policy breached | Baseline v1.0 §7 |
| 13 | Learning | Unpublishing Progress Preservation | Unpublishing or suspending a programme never deletes existing enrolments or progress | Programme ID, unpublish reason | Status `suspended` | Preserves learner access rights | Baseline v1.0 §7 |
| 14 | Learning | Paid Enrolment Payment Gate | Paid courses require verified payment allocation before granting access | Payment Allocation ID, User ID | Active enrolment record | Enrolment denied on unverified payment | Baseline v1.0 §7 |
| 15 | Learning | Controlled Free Enrolment | Free courses follow clean enrollment without fabricated payment records | User ID, Programme ID | Active free enrolment | Unique active enrolment violation on duplicate | Baseline v1.0 §7 |
| 16 | Learning | Independent Learning Boundary | Enrolment and course purchase never creates a therapist-client relationship | Enrolment creation | Enrolment only | No client relationship generated | Baseline v1.0 §7 |
| 17 | Engagement | Qualifying Engagement Relationship | Formal client-professional relationship created only via confirmed booking/session | Client ID, Pro ID, Qualifying event | `client_professional_relationships` | Profile viewing/referrals do not trigger | Baseline v1.0 §8 |
| 18 | Engagement | Versioned Intake Instruments | Clients submit questionnaires bound to immutable form versions | Form version ID, responses | `intake_submissions` & `intake_responses` | Schema validation error on missing required fields | Baseline v1.0 §8 |
| 19 | Engagement | Distinct Consent Types | Distinguishes service consent, privacy notice, session consent, and recording consent | Consent Type Code, Version ID | Immutable `consent_records` | Missing mandatory consent blocks action | Baseline v1.0 §8 |
| 20 | Engagement | Consent Withdrawal History | Withdrawing consent preserves original grant audit record | Consent Record ID, withdrawal timestamp | Status `withdrawn` | Does not destroy historical record | Baseline v1.0 §8 |
| 21 | Booking | Concurrency Slot Reservation | PostgreSQL GiST range exclusion prevents double-booking active/confirmed slots | Pro ID, `tstzrange` | `slot_reservations` hold | `exclusion_violation` if overlapping | Baseline v1.0 §8 |
| 22 | Booking | Reservation TTL & Release | Unconfirmed slot reservations expire after TTL and release hold | Reservation ID, expiry time | Status `expired` / `released` | Expired reservations cannot be confirmed | Baseline v1.0 §8 |
| 23 | Booking | Price Snapshotting | Booking records lock in the service price and currency at time of creation | Service ID, scheduled time | `bookings` with price snapshot | Subsequent service price edits do not alter booking | Baseline v1.0 §8 |
| 24 | Sessions | 1-to-1 Booking Session Link | Exactly one session entity per confirmed booking | Confirmed Booking ID | `sessions` record | Unique constraint violation if duplicate session | Baseline v1.0 §8 |
| 25 | Sessions | Meeting Replacement Support | Multiple video meeting records support room reconnect/recovery for one session | Session ID, room name | `video_meetings` instance | Status `failed` / recovery instance created | Baseline v1.0 §8 |
| 26 | Sessions | Mandatory Pre-Recording Consent | Recording metadata cannot be created without verified recording consent record | Session ID, participant consents | `recordings` metadata record | Pre-condition failure: recording rejected | Baseline v1.0 §8 |
| 27 | Sessions | Non-Fatal Recording Failure | Recording failure does not invalidate or cancel an otherwise completed session | Jibri error event | Session remains valid/completed | Recording status `failed` | Baseline v1.0 §8 |
| 28 | Payments | Provider Event Idempotency | Unique idempotency key blocks duplicate webhooks from re-executing | Idempotency key, payload | Logged `provider_events` | Duplicate bypassed without side effects | Baseline v1.0 §9 |
| 29 | Payments | Financial Obligation & Allocation | Formal settlement model separating debts from payments | Obligation ID, Payment ID, amount | `payment_allocations` record | Allocation cannot exceed obligation or payment | Baseline v1.0 §9 |
| 30 | Payments | Strict Refund Ceiling | Prevents cumulative refunds from exceeding original allocation | Allocation ID, refund amount | `refunds` record | Rejection if total refunds > allocated amount | Baseline v1.0 §9 |
| 31 | Finance | Commission Snapshotting | Snapshots the active commission rule percentage at execution time | Allocation ID, Rule ID | `commissions` snapshot | Rate changes do not retroactively alter record | Baseline v1.0 §9 |
| 32 | Finance | Double-Entry Balanced Ledger | Posted transactions require sum of debits to strictly equal sum of credits per currency | Journal entries (debits/credits) | Posted `ledger_transactions` | Trigger blocks posting if unbalanced | Baseline v1.0 §9 |
| 33 | Finance | Ledger Immutability | Posted ledger transactions and entries cannot be modified or deleted | Update/Delete statement | Operation blocked | SQL trigger exception | Baseline v1.0 §9 |
| 34 | Finance | Payout Earning Clearance | Batch payouts clear specific accrued earnings with minimum threshold (KES 1,000) | Pro ID, Earning IDs | `payouts` & `payout_items` | Rejected if below minimum threshold | Baseline v1.0 §9 |
| 35 | Support | Isolated Safeguarding Access | Highly restricted cases inaccessible to standard admins; requires explicit assignment | Case ID, Officer User ID | `safeguarding_assignments` | Access denied / RLS blocks standard users | Baseline v1.0 §10 |
| 36 | Support | Complaint vs Ticket Separation | Independent lifecycle and escalation for professional/clinical complaints | Complaint details, category | `complaints` & `complaint_reviews` | Distinct from ordinary support tickets | Baseline v1.0 §10 |
| 37 | Communication | Notification Template Versioning | Templates are versioned; published versions are immutable | Template ID, Version ID, channel | Published version | Edits require new version creation | Baseline v1.0 §10 |
| 38 | Communication | Delivery Attempt Retries | Logs channel delivery attempts and provider responses | Delivery ID, attempt counter | `delivery_attempts` log | Max retries reached sets delivery `failed` | Baseline v1.0 §10 |
| 39 | Governance | Unified Immutable Audit Events | Centralized append-only audit trail with correlation IDs | Event type, actor, resource, delta | `audit_events` row | Updates and deletes rejected by trigger | Baseline v1.0 §11 |
| 40 | Governance | Sensitive Access Audit Trail | Specialized audit capture on every read of intake, safeguarding, or recordings | Resource type, ID, actor, reason | `sensitive_access_events` row | Missing access reason rejected | Baseline v1.0 §11 |
| 41 | Governance | Data Subject Rights (DSR) Queue | Handles statutory access, erasure, and portability requests | User ID, Request type | `data_subject_requests` record | Rejection if request active | Baseline v1.0 §11 |
| 42 | Governance | Data Retention Legal Holds | Explicit holds freeze scheduled data lifecycle purge/anonymization | Entity type, Entity ID, Hold type | `data_retention_holds` active | Purge routine skips held entities | Baseline v1.0 §11 |

---

## 7. Edge Cases & Boundary Conditions

## Edge Cases
| # | Feature | Input | Observed Behavior |
|---|---------|-------|-------------------|
| 1 | Slot Reservation | Two concurrent requests for the exact same practitioner and time slot | The first transaction commits successfully; the second transaction triggers a GiST exclusion violation (`check_violation: exclude_overlapping_reservations`) and fails safely. |
| 2 | Slot Reservation | Attempt to reserve an adjacent slot sharing only an infinitesimal boundary (e.g. `[10:00, 11:00)` and `[11:00, 12:00)`) | Both succeed without conflict because `[)` half-open ranges do not overlap at boundary points. |
| 3 | Payment Webhook | Duplicate M-Pesa callback received with identical `idempotency_key` | System detects duplicate key, records event status as `duplicate`, and exits immediately without re-triggering allocation, enrolment, or ledger posting. |
| 4 | Refund Processing | Requesting a refund for KES 6,000 on a payment allocation of KES 5,000 | Database constraint / trigger validates `SUM(refunds) <= allocated_amount` and raises a validation error rejecting the refund. |
| 5 | Double-Entry Posting | Attempting to set `is_posted = TRUE` on a ledger transaction where Debits = 5000 and Credits = 4500 | Balancing trigger fires before update, detects discrepancy of 500 KES, and rolls back the transaction with an unbalance error. |
| 6 | Course Unpublishing | Moderator suspends a published programme that currently has 40 active enrolled students | Programme status transitions to `suspended`. Enrolments, lesson progress records, and financial ledger history remain untouched; existing students retain access per business rule. |
| 7 | Session Recording Creation | System attempts to persist a `recordings` row before capturing a `granted` decision in `recording_consents` | Foreign key constraint on `recording_consent_id` fails or trigger raises an exception, ensuring no recording record can exist without documented consent. |
| 8 | Safeguarding Access | Platform administrator queries `SELECT * FROM safeguarding_cases` | PostgreSQL Row-Level Security (RLS) evaluates `safeguarding_officer_isolation`. Unless the user has an explicit row in `safeguarding_assignments`, 0 rows are returned. |
| 9 | Expired Credential | Practitioner's professional board license passes its `expiry_date` | Background audit routine or trigger transitions `professional_authorizations.authorization_status` to `expired`. The user account remains active, but bookable services are disabled. |
| 10 | Data Erasure Request under Legal Hold | User submits GDPR erasure request for account deletion while an active `data_retention_holds` record exists | Data lifecycle engine identifies the active hold, flags `data_subject_requests` as `held`, and suspends the deletion workflow until the legal hold is formally released. |

---

## 8. Summary of Open Decisions & Implementation Guardrails

Per Section 16 of the Consolidated Baseline, several business and legal policies remain open. The database engineering design isolates these dependencies via extensible enums and nullable structures without blocking implementation:
1. **Age Thresholds:** Audience encompasses 13–17 and 18+. Minor consent models are represented via `consent_types` and `user_profiles.age_bracket` without hardcoding inflexible clinical rules.
2. **Commercial Defaults:** Platform commission default is set to 10.00% (`NUMERIC(5, 2)`), professional subscription default to KES 1,000 monthly / KES 10,000 annual, and minimum payout to KES 1,000. These values are encapsulated in seed data and `commission_rules` tables, allowing dynamic administrative adjustments.
3. **Clinical EHR Boundary:** No psychotherapy medical records (EHR) are implemented. Only high-level non-diagnostic `session_summaries` and structured client intake forms are stored.
4. **Communication Channels:** Email and SMS providers are abstracted through `communication_providers` and `notification_deliveries`, supporting multi-provider fallback.
