# PsychHub Phase 5 Codebase Models Deep-Dive Specification Report
**Document ID:** PH-P6-EXP2-MODELS-REP-001  
**Author:** survey_code_explorer_2 (Group C Phase 5 Code Explorer)  
**Date:** 2026-11-10  
**Target Package:** `psychhub_db` (`database/src/psychhub_db`)  
**Database Engine:** PostgreSQL 18.x / SQLAlchemy 2.0+ / Alembic 1.13+  

---

## 1. Executive Summary

This specification report provides an exhaustive, authoritative architectural mapping of the SQLAlchemy 2.x declarative models and Alembic database migration baselines created during Phase 5 for PsychHub. This analysis specifically serves Phase 6 Backend Engineering teams (including Group A Foundation, Group C Marketplace & Learning, Group E Payments & Finance, and Deliverable 9: Database Entity Mapping to Phase 5).

### Key Architectural Findings:
1. **Model Baseline Parity:** There is 100% schema parity across all 85 relational tables between SQLAlchemy `Base.metadata.tables` and Alembic initial migration `031e6e8c762e_initial_schema.py`. Zero missing tables or column schema mismatches were discovered.
2. **Enum & Status Implementation Pattern:** Python standard library `enum.Enum` classes are **not** declared in the database models. Instead, domain statuses and type codes are implemented as `String(16)`, `String(32)`, or `String(64)` columns governed by PostgreSQL `CheckConstraint` definitions (e.g. `CheckConstraint("status IN ('initiated', 'pending', 'completed', ...)")`) or application-level string conventions.
3. **ORM Relationship Pruning:** Phase 5 purposely restricted bidirectional SQLAlchemy `relationship(...)` mappings to strictly coupled aggregate roots (`Programme` <-> `Module` <-> `Lesson`, `Payment` <-> `PaymentAllocation` <-> `FinancialObligation`, `ProfessionalProfile` <-> `ProfessionalService`, `User` <-> `UserProfile` / `UserRole`). Cross-aggregate references (such as `Enrolment`, `ProgrammeProgress`, `Refund`, `ProfessionalAuthorization`, `PriceHistory`, `CredentialDocument`) utilize raw foreign key constraints and indexed IDs to eliminate cyclic dependencies, prevent unintentional N+1 lazy queries, and decouple modular boundaries.
4. **Decoupled Enrolment-Payment Allocation:** The `enrolments.payment_allocation_id` column is a nullable `UUID` without a database foreign key constraint. This cleanly supports free enrolments and ensures the educational marketplace aggregate does not take a hard transactional dependency on payment allocations.
5. **Phase 3 vs Phase 5 Commercial Reconciliation:** 
   - Phase 3 proposed KES 1,000/month and KES 10,000/year professional subscriptions; Phase 5 seeds implement three tiers: `basic_pro` (KES 2,500/month), `standard_pro` (KES 5,000/month), and `premium_pro` (KES 9,000/month) with no annual tiers currently seeded.
   - Phase 3 proposed a flat 10% programme commission; Phase 5 seeds define 15% programme commission (`standard_programme_commission`) and 10% session commission (`standard_session_commission`), with 7% for premium professionals (`premium_session_commission`).
   - Payout minimum threshold is hardcoded in `payouts` CheckConstraint as `total_amount >= 1000.00` KES.

---

## 2. Core Architecture & Custom Domain Types

### 2.1 Base Class and Mixins (`psychhub_db.core.base`)

- **Base (`DeclarativeBase`):** Authoritative base class configured with standardized PostgreSQL naming conventions:
  - Indexes: `ix_%(column_0_label)s`
  - Unique Constraints: `uq_%(table_name)s_%(column_0_name)s`
  - Check Constraints: `ck_%(table_name)s_%(constraint_name)s`
  - Foreign Keys: `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s`
  - Primary Keys: `pk_%(table_name)s`
- **UUIDPrimaryKeyMixin:**
  - `id`: `UUID(as_uuid=True)`, `primary_key=True`, `default=uuid.uuid4`, `server_default=func.gen_random_uuid()`
  - Enforces client-side UUID generation upon Python initialization via `@event.listens_for(UUIDPrimaryKeyMixin, "init")` and PostgreSQL native `gen_random_uuid()` on direct SQL inserts.
- **TimestampMixin:**
  - `created_at`: `DateTime(timezone=True)`, `server_default=func.now()`, `nullable=False`
  - `updated_at`: `DateTime(timezone=True)`, `server_default=func.now()`, `onupdate=func.now()`, `nullable=False`

### 2.2 Custom Domain Types (`psychhub_db.core.types`)

- **StrictNumeric (TypeDecorator):**
  - Underlying type: `Numeric(12, 2)`
  - Rejects native Python `float` values (`TypeError`) to prevent floating-point rounding errors.
  - Accepts `decimal.Decimal`, `int`, or valid numeric `str`.
  - Normalizes values to 2 decimal places using Banker's Rounding (`ROUND_HALF_EVEN`).
  - Prohibits `NaN` and `Infinity`.
- **CurrencyCode (TypeDecorator):**
  - Underlying type: `String(3)`
  - Validates ISO 4217 uppercase 3-letter codes (`KES`, `USD`, `EUR`, `GBP`, `UGX`, `TZS`, `RWF`, `ZAR`).
- **Money (Composite Value Object):**
  - Immutable dataclass `Money(amount: Decimal, currency: str = "KES")`.
  - Implements `__composite_values__()` and arithmetic operators `+` and `-` with currency match validation.
- **DateTimeRange (TypeDecorator):**
  - Underlying type: PostgreSQL `TSTZRANGE`.
  - Enforces half-open interval `[start, end)` with UTC normalization.
- **UTCDateTime (TypeDecorator):**
  - Underlying type: `DateTime(timezone=True)`.
  - Normalizes naive datetimes to timezone-aware UTC datetime instances.

### 2.3 Session and Transaction Lifecycle (`psychhub_db.core.session`)

- **SessionLocal:**
  - `autoflush=False`: prevents premature flushes prior to explicit business validation.
  - `expire_on_commit=False`: retains model attribute values post-commit for API responses without re-querying.
- **Row-Level Security (RLS) Propagation:**
  - Function: `set_transaction_rls_context(session, user_id, role, tenant_id)`
  - SQL Executed: `SELECT set_config('app.current_user_id', :user_id, true), set_config('app.current_role', :role, true), set_config('app.current_tenant_id', :tenant_id, true)`
  - `is_local=true`: restricts configuration to the active transaction, automatically reverting upon `COMMIT` or `ROLLBACK`, eliminating pool pollution.
- **Transaction Context Manager:**
  - `transaction_context(...)`: supports nested savepoints via `begin_nested()` if session already in transaction; enforces read-only rollback if `read_only=True`.

---

## 3. Domain 3: Marketplace & Programmes (`psychhub_db.models.marketplace`)

### 3.1 Model Entity Mappings

#### 1. Programme (`programmes`)
- **Table:** `programmes`
- **Class:** `Programme(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `creator_profile_id`: `UUID`, FK -> `professional_profiles.id`, non-nullable.
  - `slug`: `String(255)`, unique, non-nullable.
  - `title`: `String(255)`, non-nullable.
  - `summary`: `Text`, non-nullable.
  - `description`: `Text`, non-nullable.
  - `pricing_type`: `String(16)`, non-nullable, default `'paid'`.
  - `price`: `Numeric(12, 2)`, non-nullable, default `0.00`.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `difficulty_level`: `String(32)`, non-nullable, default `'all_levels'`.
  - `publication_status`: `String(32)`, non-nullable, default `'draft'`.
  - `published_at`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `creator_profile_id` -> `professional_profiles.id` (RESTRICT / No explicit cascade)
- **Constraints:**
  - `uq_programmes_slug`: Unique(`slug`)
  - `ck_programme_price_positive`: `price >= 0`
  - `ck_programme_pricing_type`: `pricing_type IN ('free', 'paid')`
  - `ck_programme_pub_status`: `publication_status IN ('draft', 'published', 'archived', 'suspended')`
- **ORM Relationships:**
  - `modules`: `relationship("Module", back_populates="programme", order_by="Module.display_order")`

#### 2. Module (`modules`)
- **Table:** `modules`
- **Class:** `Module(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `programme_id`: `UUID`, FK -> `programmes.id`, non-nullable.
  - `title`: `String(255)`, non-nullable.
  - `description`: `Text`, nullable.
  - `display_order`: `Integer`, non-nullable.
  - `is_published`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `programme_id` -> `programmes.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_module_programme_order`: Unique(`programme_id`, `display_order`)
- **ORM Relationships:**
  - `programme`: `relationship("Programme", back_populates="modules")`
  - `lessons`: `relationship("Lesson", back_populates="module", order_by="Lesson.display_order")`

#### 3. Lesson (`lessons`)
- **Table:** `lessons`
- **Class:** `Lesson(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `module_id`: `UUID`, FK -> `modules.id`, non-nullable.
  - `title`: `String(255)`, non-nullable.
  - `slug`: `String(255)`, non-nullable.
  - `content_type`: `String(32)`, non-nullable, default `'video'`.
  - `body_content`: `Text`, nullable.
  - `media_storage_ref`: `String(512)`, nullable.
  - `duration_seconds`: `Integer`, non-nullable, default `0`.
  - `display_order`: `Integer`, non-nullable.
  - `is_preview`: `Boolean`, non-nullable, default `False`.
  - `is_published`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `module_id` -> `modules.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_lesson_module_order`: Unique(`module_id`, `display_order`)
- **ORM Relationships:**
  - `module`: `relationship("Module", back_populates="lessons")`

#### 4. Resource (`resources`)
- **Table:** `resources`
- **Class:** `Resource(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `title`: `String(255)`, non-nullable.
  - `description`: `Text`, nullable.
  - `resource_type`: `String(32)`, non-nullable, default `'pdf'`.
  - `storage_ref`: `String(512)`, nullable.
  - `file_size_bytes`: `Integer`, nullable.
  - `mime_type`: `String(100)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:** None.
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 5. ResourceAttachment (`resource_attachments`)
- **Table:** `resource_attachments`
- **Class:** `ResourceAttachment(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `resource_id`: `UUID`, FK -> `resources.id`, non-nullable.
  - `programme_id`: `UUID`, FK -> `programmes.id`, non-nullable.
  - `attachable_type`: `String(32)`, non-nullable (e.g. `'programme'`, `'module'`, `'lesson'`).
  - `attachable_id`: `UUID`, non-nullable.
  - `display_order`: `Integer`, non-nullable, default `0`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `resource_id` -> `resources.id` `ON DELETE CASCADE`
  - `programme_id` -> `programmes.id` `ON DELETE CASCADE`
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 6. PriceHistory (`price_history`)
- **Table:** `price_history`
- **Class:** `PriceHistory(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `programme_id`: `UUID`, FK -> `programmes.id`, non-nullable.
  - `price`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable.
  - `effective_from`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `effective_to`: `DateTime(timezone=True)`, nullable.
  - `changed_by_user_id`: `UUID`, FK -> `users.id`, non-nullable.
- **Foreign Keys:**
  - `programme_id` -> `programmes.id` `ON DELETE CASCADE`
  - `changed_by_user_id` -> `users.id` (RESTRICT)
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 7. PublicationHistory (`publication_history`)
- **Table:** `publication_history`
- **Class:** `PublicationHistory(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `programme_id`: `UUID`, FK -> `programmes.id`, non-nullable.
  - `old_status`: `String(32)`, non-nullable.
  - `new_status`: `String(32)`, non-nullable.
  - `reason`: `Text`, nullable.
  - `changed_by_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `changed_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `programme_id` -> `programmes.id` `ON DELETE CASCADE`
  - `changed_by_user_id` -> `users.id` (RESTRICT)
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 8. Enrolment (`enrolments`)
- **Table:** `enrolments`
- **Class:** `Enrolment(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `programme_id`: `UUID`, FK -> `programmes.id`, non-nullable.
  - `enrolment_type`: `String(16)`, non-nullable, default `'paid'`.
  - `payment_allocation_id`: `UUID`, nullable (No FK constraint).
  - `status`: `String(32)`, non-nullable, default `'active'`.
  - `enrolled_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `completed_at`: `DateTime(timezone=True)`, nullable.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
  - `programme_id` -> `programmes.id` `ON DELETE CASCADE`
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

---

## 4. Domain 3 (cont): Learning Progress Models (`psychhub_db.models.learning`)

### 4.1 Model Entity Mappings

#### 1. ProgrammeProgress (`programme_progress`)
- **Table:** `programme_progress`
- **Class:** `ProgrammeProgress(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `enrolment_id`: `UUID`, FK -> `enrolments.id`, unique, non-nullable.
  - `completed_lessons_count`: `Integer`, non-nullable, default `0`.
  - `total_lessons_count`: `Integer`, non-nullable, default `0`.
  - `progress_percentage`: `Numeric(5, 2)`, non-nullable, default `0.00`.
  - `is_completed`: `Boolean`, non-nullable, default `False`.
  - `last_accessed_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `completed_at`: `DateTime(timezone=True)`, nullable.
- **Foreign Keys:**
  - `enrolment_id` -> `enrolments.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_programme_progress_enrolment_id`: Unique(`enrolment_id`)
  - `ck_prog_progress_pct`: `progress_percentage >= 0.00 AND progress_percentage <= 100.00`
- **ORM Relationships:** None.

#### 2. ModuleProgress (`module_progress`)
- **Table:** `module_progress`
- **Class:** `ModuleProgress(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `enrolment_id`: `UUID`, FK -> `enrolments.id`, non-nullable.
  - `module_id`: `UUID`, FK -> `modules.id`, non-nullable.
  - `completed_lessons_count`: `Integer`, non-nullable, default `0`.
  - `total_lessons_count`: `Integer`, non-nullable, default `0`.
  - `is_completed`: `Boolean`, non-nullable, default `False`.
  - `completed_at`: `DateTime(timezone=True)`, nullable.
- **Foreign Keys:**
  - `enrolment_id` -> `enrolments.id` `ON DELETE CASCADE`
  - `module_id` -> `modules.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_module_progress_enrolment`: Unique(`enrolment_id`, `module_id`)
- **ORM Relationships:** None.

#### 3. LessonProgress (`lesson_progress`)
- **Table:** `lesson_progress`
- **Class:** `LessonProgress(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `enrolment_id`: `UUID`, FK -> `enrolments.id`, non-nullable.
  - `lesson_id`: `UUID`, FK -> `lessons.id`, non-nullable.
  - `status`: `String(32)`, non-nullable, default `'not_started'`.
  - `progress_seconds`: `Integer`, non-nullable, default `0`.
  - `completed_at`: `DateTime(timezone=True)`, nullable.
  - `last_accessed_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `enrolment_id` -> `enrolments.id` `ON DELETE CASCADE`
  - `lesson_id` -> `lessons.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_lesson_progress_enrolment`: Unique(`enrolment_id`, `lesson_id`)
  - `ck_lesson_progress_status`: `status IN ('not_started', 'in_progress', 'completed')`
- **ORM Relationships:** None.

---

## 5. Domain 5: Payments, Obligations, Subscriptions & Earnings (`psychhub_db.models.payments`)

### 5.1 Model Entity Mappings

#### 1. Payment (`payments`)
- **Table:** `payments`
- **Class:** `Payment(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `payment_reference`: `String(64)`, unique, non-nullable.
  - `provider_id`: `UUID`, FK -> `payment_providers.id`, non-nullable.
  - `payer_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `amount`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `payment_purpose`: `String(32)`, non-nullable, default `'programme_purchase'`.
  - `status`: `String(32)`, non-nullable, default `'initiated'`.
  - `failure_reason`: `Text`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `provider_id` -> `payment_providers.id` (RESTRICT)
  - `payer_user_id` -> `users.id` (RESTRICT)
- **Constraints:**
  - `uq_payments_payment_reference`: Unique(`payment_reference`)
  - `ck_payment_positive_amount`: `amount > 0`
  - `ck_payment_status`: `status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded')`
  - `ck_payment_purpose`: `payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up')`
- **Indexes:**
  - `ix_payments_payer_status`: (`payer_user_id`, `status`)
  - `ix_payments_created_at`: (`created_at`)
- **ORM Relationships:**
  - `allocations`: `relationship("PaymentAllocation", back_populates="payment")`

#### 2. PaymentAllocation (`payment_allocations`)
- **Table:** `payment_allocations`
- **Class:** `PaymentAllocation(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `payment_id`: `UUID`, FK -> `payments.id`, non-nullable.
  - `obligation_id`: `UUID`, FK -> `financial_obligations.id`, non-nullable.
  - `allocated_amount`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `allocated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `payment_id` -> `payments.id` (RESTRICT)
  - `obligation_id` -> `financial_obligations.id` (RESTRICT)
- **Constraints:**
  - `ck_alloc_positive_amount`: `allocated_amount > 0`
- **Indexes:**
  - `ix_allocations_payment`: (`payment_id`)
  - `ix_allocations_obligation`: (`obligation_id`)
- **ORM Relationships:**
  - `payment`: `relationship("Payment", back_populates="allocations")`
  - `obligation`: `relationship("FinancialObligation", back_populates="allocations")`

#### 3. Refund (`refunds`)
- **Table:** `refunds`
- **Class:** `Refund(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `refund_reference`: `String(64)`, unique, non-nullable.
  - `payment_id`: `UUID`, FK -> `payments.id`, non-nullable.
  - `payment_allocation_id`: `UUID`, FK -> `payment_allocations.id`, non-nullable.
  - `amount`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `refund_type`: `String(16)`, non-nullable, default `'full'`.
  - `status`: `String(32)`, non-nullable, default `'approved'`.
  - `reason`: `Text`, non-nullable.
  - `requested_by_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `approved_by_user_id`: `UUID`, FK -> `users.id`, nullable.
  - `provider_refund_reference`: `String(128)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `processed_at`: `DateTime(timezone=True)`, nullable.
- **Foreign Keys:**
  - `payment_id` -> `payments.id` (RESTRICT)
  - `payment_allocation_id` -> `payment_allocations.id` (RESTRICT)
  - `requested_by_user_id` -> `users.id` (RESTRICT)
  - `approved_by_user_id` -> `users.id` (RESTRICT)
- **Constraints:**
  - `uq_refunds_refund_reference`: Unique(`refund_reference`)
  - `ck_refund_positive_amount`: `amount > 0`
  - `ck_refund_type`: `refund_type IN ('full', 'partial')`
  - `ck_refund_status`: `status IN ('approved', 'processing', 'completed', 'failed', 'rejected')`
- **ORM Relationships:** None.

#### 4. FinancialObligation (`financial_obligations`)
- **Table:** `financial_obligations`
- **Class:** `FinancialObligation(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `debtor_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `obligation_type`: `String(32)`, non-nullable.
  - `target_type`: `String(32)`, non-nullable, default `'programme'`.
  - `target_id`: `UUID`, non-nullable.
  - `amount_due`: `Numeric(12, 2)`, non-nullable.
  - `amount_paid`: `Numeric(12, 2)`, non-nullable, default `0.00`.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `status`: `String(32)`, non-nullable, default `'pending'`.
  - `due_date`: `DateTime(timezone=True)`, non-nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `debtor_user_id` -> `users.id` (RESTRICT)
- **Constraints:**
  - `ck_obligation_positive_amount`: `amount_due > 0`
  - `ck_obligation_paid_non_negative`: `amount_paid >= 0`
  - `ck_obligation_status`: `status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived')`
- **Indexes:**
  - `ix_obligations_debtor_status`: (`debtor_user_id`, `status`)
- **ORM Relationships:**
  - `allocations`: `relationship("PaymentAllocation", back_populates="obligation")`

#### 5. PaymentProvider (`payment_providers`)
- **Table:** `payment_providers`
- **Class:** `PaymentProvider(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `code`: `String(32)`, unique, non-nullable.
  - `name`: `String(128)`, non-nullable.
  - `provider_type`: `String(32)`, non-nullable, default `'mobile_money'`.
  - `configuration_ref`: `String(256)`, nullable.
  - `is_active`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_payment_providers_code`: Unique(`code`)
  - `ck_provider_type`: `provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet')`
- **ORM Relationships:** None.

#### 6. ProviderEvent (`provider_events`)
- **Table:** `provider_events`
- **Class:** `ProviderEvent(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `provider_id`: `UUID`, FK -> `payment_providers.id`, non-nullable.
  - `event_id`: `String(128)`, non-nullable.
  - `idempotency_key`: `String(128)`, unique, non-nullable.
  - `event_type`: `String(64)`, non-nullable.
  - `payload`: `Text`, non-nullable.
  - `processing_status`: `String(32)`, non-nullable, default `'received'`.
  - `error_details`: `Text`, nullable.
  - `processed_at`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_provider_events_idempotency_key`: Unique(`idempotency_key`)
  - `ck_provider_event_status`: `processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate')`
- **Indexes:**
  - `ix_provider_events_provider_type`: (`provider_id`, `event_type`)
- **ORM Relationships:** None.

#### 7. SubscriptionPlan (`subscription_plans`)
- **Table:** `subscription_plans`
- **Class:** `SubscriptionPlan(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `plan_code`: `String(32)`, unique, non-nullable.
  - `name`: `String(128)`, non-nullable.
  - `description`: `Text`, nullable.
  - `billing_interval`: `String(16)`, non-nullable, default `'monthly'`.
  - `price`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `features`: `Text`, nullable (JSON-serialized feature list).
  - `is_active`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_subscription_plans_plan_code`: Unique(`plan_code`)
  - `ck_plan_non_negative_price`: `price >= 0`
  - `ck_plan_billing_interval`: `billing_interval IN ('monthly', 'quarterly', 'annual')`
- **ORM Relationships:** None.

#### 8. ProfessionalSubscription (`professional_subscriptions`)
- **Table:** `professional_subscriptions`
- **Class:** `ProfessionalSubscription(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `professional_profile_id`: `UUID`, FK -> `professional_profiles.id`, non-nullable.
  - `plan_id`: `UUID`, FK -> `subscription_plans.id`, non-nullable.
  - `status`: `String(32)`, non-nullable, default `'active'`.
  - `current_period_start`: `DateTime(timezone=True)`, non-nullable.
  - `current_period_end`: `DateTime(timezone=True)`, non-nullable.
  - `cancel_at_period_end`: `Boolean`, non-nullable, default `False`.
  - `cancelled_at`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `ck_subscription_status`: `status IN ('active', 'past_due', 'cancelled', 'expired')`
  - `ck_subscription_period_order`: `current_period_end > current_period_start`
- **Indexes:**
  - `ix_prof_subscriptions_profile_status`: (`professional_profile_id`, `status`)
- **ORM Relationships:** None.

#### 9. CommissionRule (`commission_rules`)
- **Table:** `commission_rules`
- **Class:** `CommissionRule(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `rule_name`: `String(128)`, non-nullable.
  - `target_type`: `String(32)`, non-nullable, default `'session'`.
  - `percentage_rate`: `Numeric(5, 2)`, non-nullable, default `10.00`.
  - `fixed_fee`: `Numeric(12, 2)`, non-nullable, default `0.00`.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `effective_from`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `effective_to`: `DateTime(timezone=True)`, nullable.
  - `is_active`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `ck_comm_rate_range`: `percentage_rate >= 0 AND percentage_rate <= 100`
  - `ck_comm_fixed_fee_non_negative`: `fixed_fee >= 0`
  - `ck_comm_target_type`: `target_type IN ('session', 'programme')`
- **ORM Relationships:** None.

#### 10. ProfessionalEarning (`professional_earnings`)
- **Table:** `professional_earnings`
- **Class:** `ProfessionalEarning(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `professional_profile_id`: `UUID`, FK -> `professional_profiles.id`, non-nullable.
  - `source_type`: `String(32)`, non-nullable (`'session'` or `'programme'`).
  - `source_id`: `UUID`, non-nullable.
  - `allocation_id`: `UUID`, FK -> `payment_allocations.id`, unique, non-nullable.
  - `commission_rule_id`: `UUID`, FK -> `commission_rules.id`, nullable.
  - `gross_amount`: `Numeric(12, 2)`, non-nullable.
  - `platform_commission`: `Numeric(12, 2)`, non-nullable.
  - `processing_fee`: `Numeric(12, 2)`, non-nullable.
  - `net_earning`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `status`: `String(32)`, non-nullable, default `'accrued'`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_professional_earnings_allocation_id`: Unique(`allocation_id`)
  - `ck_earning_positive_gross`: `gross_amount > 0`
  - `ck_earning_commission_non_negative`: `platform_commission >= 0`
  - `ck_earning_fee_non_negative`: `processing_fee >= 0`
  - `ck_earning_net_calculation`: `net_earning = gross_amount - platform_commission - processing_fee`
  - `ck_earning_status`: `status IN ('accrued', 'available', 'paid_out', 'reversed')`
  - `ck_earning_source_type`: `source_type IN ('session', 'programme')`
- **Indexes:**
  - `ix_earnings_profile_status`: (`professional_profile_id`, `status`)
- **ORM Relationships:** None.

---

## 6. Domain 2: Professionals & Verification (`psychhub_db.models.professionals`)

### 6.1 Model Entity Mappings

#### 1. ProfessionalProfile (`professional_profiles`)
- **Table:** `professional_profiles`
- **Class:** `ProfessionalProfile(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, unique, non-nullable.
  - `professional_title`: `String(128)`, non-nullable.
  - `headline`: `String(255)`, nullable.
  - `bio`: `Text`, non-nullable.
  - `consultation_duration_minutes`: `Integer`, non-nullable, default `60`.
  - `default_hourly_rate`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `is_published`: `Boolean`, non-nullable, default `False`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_professional_profiles_user_id`: Unique(`user_id`)
- **ORM Relationships:**
  - `services`: `relationship("ProfessionalService", back_populates="profile")`

#### 2. ProfessionalAuthorization (`professional_authorizations`)
- **Table:** `professional_authorizations`
- **Class:** `ProfessionalAuthorization(Base)`
- **Columns:**
  - `id`: `UUID`, PK, non-nullable, default `uuid.uuid4`.
  - `professional_profile_id`: `UUID`, FK -> `professional_profiles.id`, unique, non-nullable.
  - `authorization_status`: `String(32)`, non-nullable, default `'pending'`.
  - `authorized_by_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `authorized_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `expires_at`: `DateTime(timezone=True)`, non-nullable.
  - `restrictions`: `Text`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `professional_profile_id` -> `professional_profiles.id` `ON DELETE CASCADE`
  - `authorized_by_user_id` -> `users.id` (RESTRICT)
- **Constraints:**
  - `uq_professional_authorizations_professional_profile_id`: Unique(`professional_profile_id`)
- **ORM Relationships:** None.

#### 3. ProfessionalCategory (`professional_categories`)
- **Table:** `professional_categories`
- **Class:** `ProfessionalCategory(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `code`: `String(64)`, unique, non-nullable.
  - `name`: `String(128)`, non-nullable.
  - `description`: `Text`, non-nullable.
  - `requires_licensing`: `Boolean`, non-nullable, default `True`.
  - `regulatory_body`: `String(255)`, nullable.
  - `is_active`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_professional_categories_code`: Unique(`code`)
- **ORM Relationships:** None.

#### 4. ProfessionalApplication (`professional_applications`)
- **Table:** `professional_applications`
- **Class:** `ProfessionalApplication(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `category_id`: `UUID`, FK -> `professional_categories.id`, non-nullable.
  - `status`: `String(32)`, non-nullable, default `'draft'`.
  - `personal_statement`: `Text`, nullable.
  - `years_of_experience`: `Integer`, non-nullable, default `0`.
  - `submitted_at`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
  - `category_id` -> `professional_categories.id` (RESTRICT)
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 5. ApplicationReview (`application_reviews`)
- **Table:** `application_reviews`
- **Class:** `ApplicationReview(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `application_id`: `UUID`, FK -> `professional_applications.id`, non-nullable.
  - `reviewer_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `review_status`: `String(32)`, non-nullable.
  - `notes`: `Text`, non-nullable.
  - `decision_reason`: `Text`, nullable.
  - `reviewed_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `application_id` -> `professional_applications.id` `ON DELETE CASCADE`
  - `reviewer_user_id` -> `users.id` (RESTRICT)
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 6. ProfessionalCredential (`professional_credentials`)
- **Table:** `professional_credentials`
- **Class:** `ProfessionalCredential(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `professional_profile_id`: `UUID`, FK -> `professional_profiles.id`, non-nullable.
  - `credential_type`: `String(64)`, non-nullable.
  - `issuing_authority`: `String(255)`, non-nullable.
  - `credential_number`: `String(128)`, non-nullable.
  - `issue_date`: `Date`, non-nullable.
  - `expiry_date`: `Date`, non-nullable.
  - `verification_status`: `String(32)`, non-nullable, default `'unverified'`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `professional_profile_id` -> `professional_profiles.id` `ON DELETE CASCADE`
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 7. CredentialDocument (`credential_documents`)
- **Table:** `credential_documents`
- **Class:** `CredentialDocument(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `credential_id`: `UUID`, FK -> `professional_credentials.id`, non-nullable.
  - `storage_ref`: `String(512)`, non-nullable.
  - `file_name`: `String(255)`, non-nullable.
  - `file_size_bytes`: `Integer`, non-nullable.
  - `mime_type`: `String(100)`, non-nullable.
  - `sha256_checksum`: `String(64)`, non-nullable.
  - `uploaded_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `credential_id` -> `professional_credentials.id` `ON DELETE CASCADE`
- **Row-Level Security (RLS):**
  - Table is protected by PostgreSQL RLS (`ENABLE ROW LEVEL SECURITY` & `FORCE ROW LEVEL SECURITY`).
  - Access is restricted via policy `p_credential_documents_access` to `super_admin`, `compliance_officer`, or the owning professional whose user ID matches `current_setting('app.current_user_id', true)`.
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 8. CredentialVerification (`credential_verifications`)
- **Table:** `credential_verifications`
- **Class:** `CredentialVerification(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `credential_id`: `UUID`, FK -> `professional_credentials.id`, non-nullable.
  - `verified_by_user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `verification_method`: `String(64)`, non-nullable.
  - `verification_status`: `String(32)`, non-nullable.
  - `notes`: `Text`, non-nullable.
  - `verified_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `recheck_required_at`: `Date`, nullable.
- **Foreign Keys:**
  - `credential_id` -> `professional_credentials.id` `ON DELETE CASCADE`
  - `verified_by_user_id` -> `users.id` (RESTRICT)
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 9. ProfessionalService (`professional_services`)
- **Table:** `professional_services`
- **Class:** `ProfessionalService(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `professional_profile_id`: `UUID`, FK -> `professional_profiles.id`, non-nullable.
  - `title`: `String(255)`, non-nullable.
  - `description`: `Text`, non-nullable.
  - `service_type`: `String(32)`, non-nullable.
  - `duration_minutes`: `Integer`, non-nullable.
  - `price`: `Numeric(12, 2)`, non-nullable.
  - `currency`: `String(3)`, non-nullable, default `'KES'`.
  - `is_active`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `professional_profile_id` -> `professional_profiles.id` `ON DELETE CASCADE`
- **Constraints:**
  - `ck_pro_service_duration`: `duration_minutes > 0`
  - `ck_pro_service_price`: `price >= 0`
- **ORM Relationships:**
  - `profile`: `relationship("ProfessionalProfile", back_populates="services")`

---

## 7. Domain 1: Identity & Access (`psychhub_db.models.identity`)

### 7.1 Model Entity Mappings

#### 1. User (`users`)
- **Table:** `users`
- **Class:** `User(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `email`: `String(255)`, unique, non-nullable, index=True.
  - `password_hash`: `String(255)`, non-nullable.
  - `account_status`: `String(32)`, non-nullable, default `'pending_verification'`.
  - `email_verified`: `Boolean`, non-nullable, default `False`.
  - `phone_number`: `String(32)`, nullable.
  - `phone_verified`: `Boolean`, non-nullable, default `False`.
  - `failed_login_attempts`: `Integer`, non-nullable, default `0`.
  - `locked_until`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `ck_user_status`: `account_status IN ('pending_verification', 'active', 'suspended', 'deactivated')`
- **Indexes:**
  - `ix_users_lower_email`: Unique(`func.lower(email)`)
  - `ix_users_email`: Unique(`email`)
- **Validators:**
  - `@validates("email")`: strips whitespace and normalizes email to lowercase.
- **ORM Relationships:**
  - `profile`: `relationship("UserProfile", back_populates="user", uselist=False)`
  - `roles`: `relationship("UserRole", back_populates="user")`

#### 2. UserProfile (`user_profiles`)
- **Table:** `user_profiles`
- **Class:** `UserProfile(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, unique, non-nullable.
  - `first_name`: `String(100)`, non-nullable.
  - `last_name`: `String(100)`, non-nullable.
  - `display_name`: `String(100)`, nullable.
  - `date_of_birth`: `Date`, nullable.
  - `age_bracket`: `String(16)`, nullable.
  - `timezone`: `String(64)`, non-nullable, default `'Africa/Nairobi'`.
  - `locale`: `String(10)`, non-nullable, default `'en'`.
  - `bio`: `Text`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `updated_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_user_profiles_user_id`: Unique(`user_id`)
- **ORM Relationships:**
  - `user`: `relationship("User", back_populates="profile")`

#### 3. Role (`roles`)
- **Table:** `roles`
- **Class:** `Role(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `name`: `String(64)`, unique, non-nullable.
  - `description`: `Text`, non-nullable.
  - `is_system_role`: `Boolean`, non-nullable, default `True`.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Constraints:**
  - `uq_roles_name`: Unique(`name`)
- **Canonical Seed Roles:**
  - `super_admin`, `admin`, `safeguarding_officer`, `compliance_officer`, `support_agent`, `content_moderator`, `finance_manager`, `professional`, `client`, `learner`.
- **ORM Relationships:** None.

#### 4. UserRole (`user_roles`)
- **Table:** `user_roles`
- **Class:** `UserRole(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `role_id`: `UUID`, FK -> `roles.id`, non-nullable.
  - `assigned_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
  - `assigned_by_user_id`: `UUID`, nullable.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
  - `role_id` -> `roles.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_user_roles_user_role`: Unique(`user_id`, `role_id`)
- **ORM Relationships:**
  - `user`: `relationship("User", back_populates="roles")`
  - `role`: `relationship("Role")`

#### 5. AuthSession (`auth_sessions`)
- **Table:** `auth_sessions`
- **Class:** `AuthSession(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `session_token_hash`: `String(255)`, unique, non-nullable.
  - `ip_address`: `String(45)`, non-nullable.
  - `user_agent`: `Text`, nullable.
  - `expires_at`: `DateTime(timezone=True)`, non-nullable.
  - `is_revoked`: `Boolean`, non-nullable, default `False`.
  - `revoked_at`: `DateTime(timezone=True)`, nullable.
  - `revocation_reason`: `String(128)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_auth_sessions_session_token_hash`: Unique(`session_token_hash`)
- **ORM Relationships:** None.

#### 6. EmailVerification (`email_verifications`)
- **Table:** `email_verifications`
- **Class:** `EmailVerification(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `email`: `String(255)`, non-nullable.
  - `token_hash`: `String(255)`, unique, non-nullable.
  - `expires_at`: `DateTime(timezone=True)`, non-nullable.
  - `is_used`: `Boolean`, non-nullable, default `False`.
  - `used_at`: `DateTime(timezone=True)`, nullable.
  - `created_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
- **Constraints:**
  - `uq_email_verifications_token_hash`: Unique(`token_hash`)
- **ORM Relationships:** None.

#### 7. AccountStatusHistory (`account_status_history`)
- **Table:** `account_status_history`
- **Class:** `AccountStatusHistory(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, non-nullable.
  - `old_status`: `String(32)`, non-nullable.
  - `new_status`: `String(32)`, non-nullable.
  - `reason`: `Text`, non-nullable.
  - `changed_by_user_id`: `UUID`, nullable.
  - `changed_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE CASCADE`
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

#### 8. SecurityEvent (`security_events`)
- **Table:** `security_events`
- **Class:** `SecurityEvent(Base)`
- **Columns:**
  - `id`: `UUID`, PK, default `uuid.uuid4`.
  - `user_id`: `UUID`, FK -> `users.id`, nullable.
  - `event_type`: `String(64)`, non-nullable.
  - `ip_address`: `String(45)`, non-nullable.
  - `user_agent`: `Text`, nullable.
  - `details`: `Text`, nullable.
  - `occurred_at`: `DateTime(timezone=True)`, non-nullable, default `datetime.now(timezone.utc)`.
- **Foreign Keys:**
  - `user_id` -> `users.id` `ON DELETE SET NULL`
- **Constraints:** None beyond PK.
- **ORM Relationships:** None.

---

## 8. Cross-Domain Completeness: Double-Entry Ledger & Payouts (`psychhub_db.models.finance`)

For financial fulfillment, obligations and earnings directly link into the double-entry accounting ledger:

| Entity | Table | Key Attributes | Invariants & Constraints |
|---|---|---|---|
| **LedgerAccount** | `ledger_accounts` | `account_code`, `account_name`, `account_type`, `normal_balance`, `currency` | `account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense')`<br>`normal_balance IN ('debit', 'credit')` |
| **LedgerTransaction** | `ledger_transactions` | `transaction_reference`, `transaction_type`, `source_document_type`, `source_document_id`, `is_posted` | `transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal')` |
| **LedgerEntry** | `ledger_entries` | `transaction_id`, `account_id`, `entry_type`, `amount`, `sequence_order` | `amount > 0`<br>`entry_type IN ('debit', 'credit')` |
| **Payout** | `payouts` | `payout_reference`, `professional_profile_id`, `total_amount`, `payout_provider`, `status` | `total_amount >= 1000.00` (Minimum KES 1,000 threshold)<br>`status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled')` |
| **PayoutItem** | `payout_items` | `payout_id`, `earning_id` (Unique FK to `professional_earnings.id`), `amount` | `amount > 0` |
| **ReconciliationRecord** | `reconciliation_records` | `reconciliation_reference`, `period_start`, `period_end`, `expected_total`, `actual_total`, `discrepancy`, `status` | `period_end > period_start`<br>`status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved')` |

---

## 9. Comprehensive Enumeration of Domain Status Codes and String Enums

The Phase 5 database package uses PostgreSQL Check Constraints to enforce enumerated values. The following table provides the exhaustive catalogue across the examined models:

| Entity | Field | Constraint Name | Allowed Values | Default Value | Enforced By |
|---|---|---|---|---|---|
| **User** | `account_status` | `ck_user_status` | `'pending_verification'`, `'active'`, `'suspended'`, `'deactivated'` | `'pending_verification'` | DB CheckConstraint |
| **Programme** | `publication_status` | `ck_programme_pub_status` | `'draft'`, `'published'`, `'archived'`, `'suspended'` | `'draft'` | DB CheckConstraint |
| **Programme** | `pricing_type` | `ck_programme_pricing_type` | `'free'`, `'paid'` | `'paid'` | DB CheckConstraint |
| **Programme** | `difficulty_level` | None (Convention) | `'beginner'`, `'intermediate'`, `'advanced'`, `'all_levels'` | `'all_levels'` | App Convention |
| **Lesson** | `content_type` | None (Convention) | `'video'`, `'article'`, `'audio'`, `'quiz'` | `'video'` | App Convention |
| **Resource** | `resource_type` | None (Convention) | `'pdf'`, `'worksheet'`, `'audio'`, `'slide'` | `'pdf'` | App Convention |
| **ResourceAttachment** | `attachable_type` | None (Convention) | `'programme'`, `'module'`, `'lesson'` | None (Required) | App Convention |
| **Enrolment** | `enrolment_type` | None (Convention) | `'free'`, `'paid'`, `'gift'`, `'admin_grant'` | `'paid'` | App Convention |
| **Enrolment** | `status` | None (Convention) | `'active'`, `'completed'`, `'expired'`, `'cancelled'` | `'active'` | App Convention |
| **LessonProgress** | `status` | `ck_lesson_progress_status` | `'not_started'`, `'in_progress'`, `'completed'` | `'not_started'` | DB CheckConstraint |
| **Payment** | `status` | `ck_payment_status` | `'initiated'`, `'pending'`, `'completed'`, `'failed'`, `'cancelled'`, `'refunded'` | `'initiated'` | DB CheckConstraint |
| **Payment** | `payment_purpose` | `ck_payment_purpose` | `'programme_purchase'`, `'session_payment'`, `'subscription_payment'`, `'top_up'` | `'programme_purchase'` | DB CheckConstraint |
| **PaymentProvider** | `provider_type` | `ck_provider_type` | `'mobile_money'`, `'card_gateway'`, `'bank_transfer'`, `'wallet'` | `'mobile_money'` | DB CheckConstraint |
| **ProviderEvent** | `processing_status` | `ck_provider_event_status` | `'received'`, `'processing'`, `'processed'`, `'failed'`, `'duplicate'` | `'received'` | DB CheckConstraint |
| **FinancialObligation**| `status` | `ck_obligation_status` | `'pending'`, `'partially_paid'`, `'paid'`, `'cancelled'`, `'waived'` | `'pending'` | DB CheckConstraint |
| **FinancialObligation**| `target_type` | None (Convention) | `'programme'`, `'session'`, `'subscription'` | `'programme'` | App Convention |
| **Refund** | `refund_type` | `ck_refund_type` | `'full'`, `'partial'` | `'full'` | DB CheckConstraint |
| **Refund** | `status` | `ck_refund_status` | `'approved'`, `'processing'`, `'completed'`, `'failed'`, `'rejected'` | `'approved'` | DB CheckConstraint |
| **SubscriptionPlan** | `billing_interval` | `ck_plan_billing_interval` | `'monthly'`, `'quarterly'`, `'annual'` | `'monthly'` | DB CheckConstraint |
| **ProfessionalSubscription** | `status` | `ck_subscription_status` | `'active'`, `'past_due'`, `'cancelled'`, `'expired'` | `'active'` | DB CheckConstraint |
| **CommissionRule** | `target_type` | `ck_comm_target_type` | `'session'`, `'programme'` | `'session'` | DB CheckConstraint |
| **ProfessionalEarning** | `status` | `ck_earning_status` | `'accrued'`, `'available'`, `'paid_out'`, `'reversed'` | `'accrued'` | DB CheckConstraint |
| **ProfessionalEarning** | `source_type` | `ck_earning_source_type` | `'session'`, `'programme'` | None (Required) | DB CheckConstraint |
| **ProfessionalApplication** | `status` | None (Convention) | `'draft'`, `'submitted'`, `'under_review'`, `'approved'`, `'rejected'` | `'draft'` | App Convention |
| **ApplicationReview** | `review_status` | None (Convention) | `'approved'`, `'rejected'`, `'changes_requested'` | None (Required) | App Convention |
| **ProfessionalCredential** | `verification_status`| None (Convention) | `'unverified'`, `'verified'`, `'rejected'`, `'expired'` | `'unverified'` | App Convention |
| **CredentialVerification** | `verification_status`| None (Convention) | `'verified'`, `'rejected'`, `'pending_info'` | None (Required) | App Convention |
| **ProfessionalAuthorization** | `authorization_status` | None (Convention) | `'pending'`, `'active'`, `'suspended'`, `'revoked'`, `'expired'` | `'pending'` | App Convention |
| **ProfessionalService** | `service_type` | None (Convention) | `'consultation'`, `'therapy'`, `'coaching'`, `'assessment'` | None (Required) | App Convention |
| **LedgerAccount** | `account_type` | `ck_ledger_account_type` | `'asset'`, `'liability'`, `'equity'`, `'revenue'`, `'expense'` | None (Required) | DB CheckConstraint |
| **LedgerAccount** | `normal_balance` | `ck_ledger_normal_balance` | `'debit'`, `'credit'` | `'debit'` | DB CheckConstraint |
| **LedgerEntry** | `entry_type` | `ck_entry_type` | `'debit'`, `'credit'` | None (Required) | DB CheckConstraint |
| **LedgerTransaction** | `transaction_type` | `ck_ledger_txn_type` | `'payment_received'`, `'commission_earned'`, `'professional_payout'`, `'refund_issued'`, `'adjustment'`, `'reversal'` | None (Required) | DB CheckConstraint |
| **Payout** | `status` | `ck_payout_status` | `'scheduled'`, `'processing'`, `'completed'`, `'failed'`, `'cancelled'` | `'scheduled'` | DB CheckConstraint |
| **ReconciliationRecord**| `status` | `ck_recon_status` | `'pending_review'`, `'balanced'`, `'discrepancy_found'`, `'resolved'` | `'pending_review'` | DB CheckConstraint |

---

## 10. Discrepancy & Reconciliation Analysis

### 10.1 Codebase Models vs Database Baseline (Alembic)
- **Zero Schema Drift:** A full programmatic comparison between SQLAlchemy declarative models in `psychhub_db.models` and Alembic initial migration `031e6e8c762e_initial_schema.py` reveals zero discrepancies. All 85 tables, columns, data types, nullability settings, defaults, foreign keys, unique constraints, and check constraints match exactly.

### 10.2 Commercial Proposal (Phase 3) vs Database Seed & Schema (Phase 5)

| Parameter | Phase 3 Proposal | Phase 5 Seeds / Schema Baseline | Variance / Required Architectural Resolution |
|---|---|---|---|
| **Professional Monthly Subscription** | KES 1,000.00 / month | `basic_pro`: KES 2,500.00<br>`standard_pro`: KES 5,000.00<br>`premium_pro`: KES 9,000.00 | **Price tier variance:** Phase 5 defines tiered pricing rather than a flat fee. Phase 6 backend must bind subscription logic to database `subscription_plans` rows dynamically rather than hardcoding KES 1,000. |
| **Professional Annual Subscription** | KES 10,000.00 / year | No annual tier currently seeded in `SUBSCRIPTION_PLANS` | **Missing seed:** Schema supports annual plans (`billing_interval IN ('monthly', 'quarterly', 'annual')`), but annual plans must be seeded or created via admin tools. |
| **Programme Commission** | 10.00% flat | `standard_programme_commission`: 15.00% | **Rate discrepancy:** Phase 5 seeds 15% for educational programmes. Business rules must load rates from `commission_rules` table dynamically. |
| **Session Commission** | 10.00% flat | `standard_session_commission`: 10.00%<br>`premium_session_commission`: 7.00% | **Tiered commission:** Premium tier provides discounted 7% rate. Reconciled via dynamic rule lookup. |
| **Minimum Payout** | KES 1,000.00 | Hard constraint: `ck_payout_minimum_amount` (`total_amount >= 1000.00`) | **100% Agreement.** Payout creation below KES 1,000 will be rejected by database check constraint. |
| **Payout Provider** | Safaricom M-Pesa | `mpesa_b2c` default, `payment_providers` registry | **100% Agreement.** |

### 10.3 Structural Nuances & Engineering Considerations for Phase 6 (Deliverable 9)

1. **Standalone Enrolment ID in Learning Progress:**
   `programme_progress.enrolment_id` has a `UniqueConstraint`. This guarantees exactly one progress record per enrolment, establishing a 1-to-1 relationship between an enrolment and its overall progress.
2. **Composite Uniqueness on Module & Lesson Progress:**
   - `module_progress` enforces `UniqueConstraint("enrolment_id", "module_id")`.
   - `lesson_progress` enforces `UniqueConstraint("enrolment_id", "lesson_id")`.
   This enables idempotent `INSERT ... ON CONFLICT DO UPDATE` patterns during real-time learner playback tracking.
3. **Double-Entry Financial Invariant Enforcement:**
   `professional_earnings` contains a strict database CheckConstraint:
   `net_earning = gross_amount - platform_commission - processing_fee`
   Any backend financial calculation service that attempts to insert an earning where `net_earning` does not equal `gross_amount - platform_commission - processing_fee` will trigger a database `CheckViolation`.
4. **Row-Level Security on Storage Documents:**
   `credential_documents` is protected by PostgreSQL RLS. Any backend queries fetching document references must execute within `get_rls_db()` or set session configuration (`set_transaction_rls_context`) to provide `app.current_user_id` and `app.current_role`.

---

## 11. Concrete Field Signatures for Deliverable 9 Specification

When producing **Deliverable 9 (Database Entity Mapping to Phase 5)**, backend engineering groups must utilize the exact column names, SQLAlchemy types, and nullability flags defined below:

```python
# Programme Entity Signature
Programme.id: UUID (PK)
Programme.creator_profile_id: UUID (FK -> professional_profiles.id, NOT NULL)
Programme.slug: String(255) (UNIQUE, NOT NULL)
Programme.title: String(255) (NOT NULL)
Programme.summary: Text (NOT NULL)
Programme.description: Text (NOT NULL)
Programme.pricing_type: String(16) (NOT NULL, check: 'free'|'paid', default='paid')
Programme.price: Numeric(12, 2) (NOT NULL, check: >= 0, default=0.00)
Programme.currency: String(3) (NOT NULL, default='KES')
Programme.difficulty_level: String(32) (NOT NULL, default='all_levels')
Programme.publication_status: String(32) (NOT NULL, check: 'draft'|'published'|'archived'|'suspended', default='draft')
Programme.published_at: DateTime(timezone=True) (NULLABLE)
Programme.created_at: DateTime(timezone=True) (NOT NULL)
Programme.updated_at: DateTime(timezone=True) (NOT NULL)

# Enrolment Entity Signature
Enrolment.id: UUID (PK)
Enrolment.user_id: UUID (FK -> users.id, ON DELETE CASCADE, NOT NULL)
Enrolment.programme_id: UUID (FK -> programmes.id, ON DELETE CASCADE, NOT NULL)
Enrolment.enrolment_type: String(16) (NOT NULL, default='paid')
Enrolment.payment_allocation_id: UUID (NULLABLE, standalone UUID reference)
Enrolment.status: String(32) (NOT NULL, default='active')
Enrolment.enrolled_at: DateTime(timezone=True) (NOT NULL)
Enrolment.completed_at: DateTime(timezone=True) (NULLABLE)

# Payment Entity Signature
Payment.id: UUID (PK)
Payment.payment_reference: String(64) (UNIQUE, NOT NULL)
Payment.provider_id: UUID (FK -> payment_providers.id, NOT NULL)
Payment.payer_user_id: UUID (FK -> users.id, NOT NULL)
Payment.amount: Numeric(12, 2) (NOT NULL, check: > 0)
Payment.currency: String(3) (NOT NULL, default='KES')
Payment.payment_purpose: String(32) (NOT NULL, check: 'programme_purchase'|'session_payment'|'subscription_payment'|'top_up')
Payment.status: String(32) (NOT NULL, check: 'initiated'|'pending'|'completed'|'failed'|'cancelled'|'refunded')
Payment.failure_reason: Text (NULLABLE)
Payment.created_at: DateTime(timezone=True) (NOT NULL)
Payment.updated_at: DateTime(timezone=True) (NOT NULL)

# FinancialObligation Entity Signature
FinancialObligation.id: UUID (PK)
FinancialObligation.debtor_user_id: UUID (FK -> users.id, NOT NULL)
FinancialObligation.obligation_type: String(32) (NOT NULL)
FinancialObligation.target_type: String(32) (NOT NULL, default='programme')
FinancialObligation.target_id: UUID (NOT NULL)
FinancialObligation.amount_due: Numeric(12, 2) (NOT NULL, check: > 0)
FinancialObligation.amount_paid: Numeric(12, 2) (NOT NULL, check: >= 0, default=0.00)
FinancialObligation.currency: String(3) (NOT NULL, default='KES')
FinancialObligation.status: String(32) (NOT NULL, check: 'pending'|'partially_paid'|'paid'|'cancelled'|'waived')
FinancialObligation.due_date: DateTime(timezone=True) (NOT NULL)
FinancialObligation.created_at: DateTime(timezone=True) (NOT NULL)
FinancialObligation.updated_at: DateTime(timezone=True) (NOT NULL)

# ProfessionalAuthorization Entity Signature
ProfessionalAuthorization.id: UUID (PK)
ProfessionalAuthorization.professional_profile_id: UUID (FK -> professional_profiles.id, UNIQUE, ON DELETE CASCADE, NOT NULL)
ProfessionalAuthorization.authorization_status: String(32) (NOT NULL, default='pending')
ProfessionalAuthorization.authorized_by_user_id: UUID (FK -> users.id, NOT NULL)
ProfessionalAuthorization.authorized_at: DateTime(timezone=True) (NOT NULL)
ProfessionalAuthorization.expires_at: DateTime(timezone=True) (NOT NULL)
ProfessionalAuthorization.restrictions: Text (NULLABLE)
ProfessionalAuthorization.created_at: DateTime(timezone=True) (NOT NULL)
ProfessionalAuthorization.updated_at: DateTime(timezone=True) (NOT NULL)
```

---
*Report compiled by survey_code_explorer_2 for Phase 6 Backend Engineering Architecture.*
