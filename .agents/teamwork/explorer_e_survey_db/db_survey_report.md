# PsychHub Phase 6 Group E: Comprehensive Database Architecture & Entity Survey Report

**Document Identifier:** `PSYCHHUB-P6-WS10-WS11-DB-SURVEY-01`  
**Author:** `explorer_e_survey_db` (Lead Database Explorer, Group E)  
**Target Repository Path:** `c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\explorer_e_survey_db\db_survey_report.md`  
**Governing Group:** Group E (Finance, Payments, Subscriptions, Ledger, Payouts)  
**Investigation Target:** Standalone Database Package (`database/`) vs Phase 6 Group E Specifications (`docs/specifications/phase6/group_e/`)  
**Timestamp:** 2026-11-10T23:42:00Z  

---

## 1. Executive Summary & Package Architecture

A thorough inspection of the standalone database package at `c:\Users\Ledisha\Desktop\PsychHub\database\` was conducted, evaluating its SQLAlchemy declarative models, PostgreSQL catalog, Alembic migration history, custom triggers, seed datasets, and test harnesses against the governing Phase 6 Group E technical specifications (`docs/specifications/phase6/group_e/database_entity_mapping_to_phase5.md`).

### Key High-Level Findings:
1. **Standalone Package Design**: The database layer is isolated in `database/` under package name `psychhub-db` (`src/psychhub_db`). It utilizes SQLAlchemy 2.0.30, Alembic 1.13.0, and `psycopg` 3.2.0 (C-extension / binary).
2. **PostgreSQL 18 Compatibility**: Full connectivity verified on `localhost:5432` across primary databases `psychhub_db` (production/dev catalog) and `psychhub_test` (test catalog).
3. **100% Fixed-Point Decimal Compliance**: Every monetary column across all 16 financial entities is strictly defined as PostgreSQL `NUMERIC(12, 2)` (Python `Decimal`), and commission rates are `NUMERIC(5, 2)`. Zero floating-point (`float`, `double precision`, `real`) data types exist in any financial entity.
4. **Complete Entity Mapping**: All 16 financial and payment entities detailed in `database_entity_mapping_to_phase5.md` exist in the canonical codebase (`psychhub_db.models.payments` and `psychhub_db.models.finance`) and are physically deployed in the PostgreSQL schema under baseline Alembic migration `031e6e8c762e`.
5. **Alembic History Status**: Current database head is at revision `031e6e8c762e` (`031e6e8c762e_initial_schema.py`). Zero pending migrations exist. Wave 1 policy of "Zero DDL Changes / Zero New Migrations" is 100% respected.
6. **Passing Test Suites**: All 112 automated test cases in `database/tests/` pass synchronously in 19.27 seconds, including dedicated test suites for general ledger balancing (`test_ledger_balancing.py`), payment webhook idempotency and refund ceilings (`test_payment_idempotency.py`), and end-to-end finance workflows (`test_workflow_09_10_11_finance_ledger_payout.py`).
7. **Critical Discrepancies Identified**:
   - **Status Enum Mismatches**: Mock test stubs in `tests/schema_helper.py` lack check constraints, allowing tests to pass with non-standard statuses (`'successful'` instead of `'completed'`; `'fulfilled'` instead of `'paid'`). Writing those values against canonical models in PostgreSQL will trigger check constraint violations (`ck_payments_ck_payment_status`, `ck_financial_obligations_ck_obligation_status`).
   - **`in_payout` Lifecycle Enum Omission**: `ck_professional_earnings_ck_earning_status` allows only `'accrued', 'available', 'paid_out', 'reversed'`. The lifecycle specification's proposed `'in_payout'` state does not exist in the database check constraint.
   - **Trigger Attachment Omission**: PostgreSQL function `enforce_posted_ledger_immutability()` includes logic to guard `ledger_transactions`, but the trigger `trg_ledger_entry_immutable` was only attached to `ledger_entries`, leaving `ledger_transactions` without an immutability trigger.
   - **Absence of Invoices & Wallets Tables**: Both tables are absent by design. Invoicing must be synthesized dynamically via SQL views over `financial_obligations` and `payment_allocations`.

---

## 2. Table-by-Table Technical Entity Catalogue (All 16 Tables)

The Phase 5 database establishes 16 financial and payment tables split across two domain submodules:
- `psychhub_db.models.payments` (10 tables)
- `psychhub_db.models.finance` (6 tables)

### 2.1 Payments Domain (`psychhub_db.models.payments`)

#### 1. `payment_providers` (Model: `PaymentProvider`)
- **Table Name:** `payment_providers`
- **Module:** `psychhub_db.models.payments` (Lines 37–66)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Description |
  |:---|:---|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | Unique provider identifier (UUIDv4) |
  | `code` | `varchar(32)` | NO | None | Unique identifier (e.g. `'mpesa_c2b'`, `'mpesa_b2c'`, `'card_gateway'`) |
  | `name` | `varchar(128)` | NO | None | Human-readable provider name |
  | `provider_type` | `varchar(32)` | NO | `'mobile_money'` | Provider category |
  | `configuration_ref`| `varchar(256)` | YES | None | Pointer to external vault configuration (never raw secrets) |
  | `is_active` | `boolean` | NO | `True` | Active status flag |
  | `created_at` | `timestamptz` | NO | `utcnow` | Creation audit timestamp |
- **Constraints & Indexes:**
  - `pk_payment_providers`: `PRIMARY KEY (id)`
  - `uq_payment_providers_code`: `UNIQUE (code)`
  - `ck_payment_providers_ck_provider_type`: `CHECK (provider_type IN ('mobile_money', 'card_gateway', 'bank_transfer', 'wallet'))`

---

#### 2. `payments` (Model: `Payment`)
- **Table Name:** `payments`
- **Module:** `psychhub_db.models.payments` (Lines 73–127)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Core transaction ID |
  | `payment_reference`| `varchar(64)` | NO | None | - | Unique system payment reference (e.g. `PAY-...`) |
  | `provider_id` | `uuid` | NO | None | - | FK to `payment_providers.id` (RESTRICT) |
  | `payer_user_id` | `uuid` | NO | None | - | FK to `users.id` (RESTRICT) |
  | `amount` | `numeric(12, 2)` | NO | None | 12, 2 | Monetary gross amount (verified decimal) |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | ISO-4217 3-letter currency code |
  | `payment_purpose` | `varchar(32)` | NO | `'programme_purchase'` | - | Purpose classification |
  | `status` | `varchar(32)` | NO | `'initiated'` | - | Payment lifecycle state |
  | `failure_reason` | `text` | YES | None | - | Provider error payload / message |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Initiation timestamp |
  | `updated_at` | `timestamptz` | NO | `utcnow` | - | Last modification timestamp |
- **Foreign Keys:**
  - `fk_payments_provider_id_payment_providers`: `FOREIGN KEY (provider_id) REFERENCES payment_providers(id)`
  - `fk_payments_payer_user_id_users`: `FOREIGN KEY (payer_user_id) REFERENCES users(id)`
- **Constraints & Indexes:**
  - `pk_payments`: `PRIMARY KEY (id)`
  - `uq_payments_payment_reference`: `UNIQUE (payment_reference)`
  - `ck_payments_ck_payment_positive_amount`: `CHECK (amount > 0)`
  - `ck_payments_ck_payment_status`: `CHECK (status IN ('initiated', 'pending', 'completed', 'failed', 'cancelled', 'refunded'))`
  - `ck_payments_ck_payment_purpose`: `CHECK (payment_purpose IN ('programme_purchase', 'session_payment', 'subscription_payment', 'top_up'))`
  - `ix_payments_payer_status`: `INDEX (payer_user_id, status)`
  - `ix_payments_created_at`: `INDEX (created_at)`

---

#### 3. `provider_events` (Model: `ProviderEvent`)
- **Table Name:** `provider_events`
- **Module:** `psychhub_db.models.payments` (Lines 134–171)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Description |
  |:---|:---|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | Event record ID |
  | `provider_id` | `uuid` | NO | None | FK to `payment_providers.id` |
  | `event_id` | `varchar(128)` | NO | None | Provider-assigned webhook event identifier |
  | `idempotency_key` | `varchar(128)` | NO | None | Globally unique idempotency key enforcing deduplication |
  | `event_type` | `varchar(64)` | NO | None | e.g. `'c2b_callback'`, `'b2c_result'`, `'stk_callback'` |
  | `payload` | `text` | NO | None | Raw webhook payload string (JSON/XML) |
  | `processing_status`| `varchar(32)` | NO | `'received'` | Ingress processing state |
  | `error_details` | `text` | YES | None | Processing failure stack or notes |
  | `processed_at` | `timestamptz` | YES | None | Completion timestamp |
  | `created_at` | `timestamptz` | NO | `utcnow` | Receipt timestamp |
- **Foreign Keys:**
  - `fk_provider_events_provider_id_payment_providers`: `FOREIGN KEY (provider_id) REFERENCES payment_providers(id)`
- **Constraints & Indexes:**
  - `pk_provider_events`: `PRIMARY KEY (id)`
  - `uq_provider_events_idempotency_key`: `UNIQUE (idempotency_key)`
  - `ck_provider_events_ck_provider_event_status`: `CHECK (processing_status IN ('received', 'processing', 'processed', 'failed', 'duplicate'))`
  - `ix_provider_events_provider_type`: `INDEX (provider_id, event_type)`

---

#### 4. `financial_obligations` (Model: `FinancialObligation`)
- **Table Name:** `financial_obligations`
- **Module:** `psychhub_db.models.payments` (Lines 178–227)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Obligation ID |
  | `debtor_user_id` | `uuid` | NO | None | - | FK to `users.id` (Client / Practitioner) |
  | `obligation_type` | `varchar(32)` | NO | None | - | e.g. `'programme_purchase'`, `'session_booking'` |
  | `target_type` | `varchar(32)` | NO | `'programme'` | - | Commercial target (`'programme'`, `'session'`, `'subscription'`) |
  | `target_id` | `uuid` | NO | None | - | Target entity UUID |
  | `amount_due` | `numeric(12, 2)` | NO | None | 12, 2 | Total obligation balance owed |
  | `amount_paid` | `numeric(12, 2)` | NO | `0.00` | 12, 2 | Cumulative amount allocated |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `status` | `varchar(32)` | NO | `'pending'` | - | Settlement status |
  | `due_date` | `timestamptz` | NO | None | - | Obligation maturity / settlement deadline |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Obligation inception timestamp |
  | `updated_at` | `timestamptz` | NO | `utcnow` | - | Last modification timestamp |
- **Foreign Keys:**
  - `fk_financial_obligations_debtor_user_id_users`: `FOREIGN KEY (debtor_user_id) REFERENCES users(id)`
- **Constraints & Indexes:**
  - `pk_financial_obligations`: `PRIMARY KEY (id)`
  - `ck_financial_obligations_ck_obligation_positive_amount`: `CHECK (amount_due > 0)`
  - `ck_financial_obligations_ck_obligation_paid_non_negative`: `CHECK (amount_paid >= 0)`
  - `ck_financial_obligations_ck_obligation_status`: `CHECK (status IN ('pending', 'partially_paid', 'paid', 'cancelled', 'waived'))`
  - `ix_obligations_debtor_status`: `INDEX (debtor_user_id, status)`

---

#### 5. `payment_allocations` (Model: `PaymentAllocation`)
- **Table Name:** `payment_allocations`
- **Module:** `psychhub_db.models.payments` (Lines 234–268)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Allocation record ID |
  | `payment_id` | `uuid` | NO | None | - | FK to `payments.id` |
  | `obligation_id` | `uuid` | NO | None | - | FK to `financial_obligations.id` |
  | `allocated_amount` | `numeric(12, 2)` | NO | None | 12, 2 | Portion of payment allocated to obligation |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `allocated_at` | `timestamptz` | NO | `utcnow` | - | Allocation timestamp |
- **Foreign Keys:**
  - `fk_payment_allocations_payment_id_payments`: `FOREIGN KEY (payment_id) REFERENCES payments(id)`
  - `fk_payment_allocations_obligation_id_financial_obligations`: `FOREIGN KEY (obligation_id) REFERENCES financial_obligations(id)`
- **Constraints & Indexes:**
  - `pk_payment_allocations`: `PRIMARY KEY (id)`
  - `ck_payment_allocations_ck_alloc_positive_amount`: `CHECK (allocated_amount > 0)`
  - `ix_allocations_payment`: `INDEX (payment_id)`
  - `ix_allocations_obligation`: `INDEX (obligation_id)`

---

#### 6. `refunds` (Model: `Refund`)
- **Table Name:** `refunds`
- **Module:** `psychhub_db.models.payments` (Lines 275–330)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Refund record ID |
  | `refund_reference` | `varchar(64)` | NO | None | - | Unique system reference (`REF-...`) |
  | `payment_id` | `uuid` | NO | None | - | FK to `payments.id` |
  | `payment_allocation_id`| `uuid` | NO | None | - | FK to `payment_allocations.id` |
  | `amount` | `numeric(12, 2)` | NO | None | 12, 2 | Refund amount |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `refund_type` | `varchar(16)` | NO | `'full'` | - | `'full'` or `'partial'` |
  | `status` | `varchar(32)` | NO | `'approved'` | - | Refund processing state |
  | `reason` | `text` | NO | None | - | Clinical or operational reason |
  | `requested_by_user_id` | `uuid` | NO | None | - | User requesting refund |
  | `approved_by_user_id` | `uuid` | YES | None | - | Manager authorizing refund |
  | `provider_refund_reference`| `varchar(128)`| YES | None | - | Gateway reversal reference |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Request timestamp |
  | `processed_at` | `timestamptz` | YES | None | - | Settlement timestamp |
- **Foreign Keys:**
  - `fk_refunds_payment_id_payments`: `FOREIGN KEY (payment_id) REFERENCES payments(id)`
  - `fk_refunds_payment_allocation_id_payment_allocations`: `FOREIGN KEY (payment_allocation_id) REFERENCES payment_allocations(id)`
  - `fk_refunds_requested_by_user_id_users`: `FOREIGN KEY (requested_by_user_id) REFERENCES users(id)`
  - `fk_refunds_approved_by_user_id_users`: `FOREIGN KEY (approved_by_user_id) REFERENCES users(id)`
- **Constraints & Indexes:**
  - `pk_refunds`: `PRIMARY KEY (id)`
  - `uq_refunds_refund_reference`: `UNIQUE (refund_reference)`
  - `ck_refunds_ck_refund_positive_amount`: `CHECK (amount > 0)`
  - `ck_refunds_ck_refund_type`: `CHECK (refund_type IN ('full', 'partial'))`
  - `ck_refunds_ck_refund_status`: `CHECK (status IN ('approved', 'processing', 'completed', 'failed', 'rejected'))`

---

#### 7. `subscription_plans` (Model: `SubscriptionPlan`)
- **Table Name:** `subscription_plans`
- **Module:** `psychhub_db.models.payments` (Lines 337–370)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Plan ID |
  | `plan_code` | `varchar(32)` | NO | None | - | Unique code (`'basic_pro'`, `'standard_pro'`, `'premium_pro'`) |
  | `name` | `varchar(128)` | NO | None | - | Plan display name |
  | `description` | `text` | YES | None | - | Marketing description |
  | `billing_interval` | `varchar(16)` | NO | `'monthly'` | - | Billing cadence |
  | `price` | `numeric(12, 2)` | NO | None | 12, 2 | Plan subscription fee |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `features` | `text` | YES | None | - | JSON string of feature flags |
  | `is_active` | `boolean` | NO | `True` | - | Active availability flag |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Creation timestamp |
- **Constraints & Indexes:**
  - `pk_subscription_plans`: `PRIMARY KEY (id)`
  - `uq_subscription_plans_plan_code`: `UNIQUE (plan_code)`
  - `ck_subscription_plans_ck_plan_non_negative_price`: `CHECK (price >= 0)`
  - `ck_subscription_plans_ck_plan_billing_interval`: `CHECK (billing_interval IN ('monthly', 'quarterly', 'annual'))`

---

#### 8. `professional_subscriptions` (Model: `ProfessionalSubscription`)
- **Table Name:** `professional_subscriptions`
- **Module:** `psychhub_db.models.payments` (Lines 377–430)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Description |
  |:---|:---|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | Subscription instance ID |
  | `professional_profile_id`| `uuid` | NO | None | FK to `professional_profiles.id` |
  | `plan_id` | `uuid` | NO | None | FK to `subscription_plans.id` |
  | `status` | `varchar(32)` | NO | `'active'` | Subscription lifecycle state |
  | `current_period_start` | `timestamptz` | NO | None | Billing cycle period start |
  | `current_period_end` | `timestamptz` | NO | None | Billing cycle period end |
  | `cancel_at_period_end` | `boolean` | NO | `False` | Auto-renewal cancellation marker |
  | `cancelled_at` | `timestamptz` | YES | None | Timestamp when cancellation was scheduled |
  | `created_at` | `timestamptz` | NO | `utcnow` | Creation timestamp |
  | `updated_at` | `timestamptz` | NO | `utcnow` | Last update timestamp |
- **Foreign Keys:**
  - `fk_professional_subscriptions_professional_profile_id_professional_profiles`: `FOREIGN KEY (professional_profile_id) REFERENCES professional_profiles(id)`
  - `fk_professional_subscriptions_plan_id_subscription_plans`: `FOREIGN KEY (plan_id) REFERENCES subscription_plans(id)`
- **Constraints & Indexes:**
  - `pk_professional_subscriptions`: `PRIMARY KEY (id)`
  - `ck_professional_subscriptions_ck_subscription_status`: `CHECK (status IN ('active', 'past_due', 'cancelled', 'expired'))`
  - `ck_professional_subscriptions_ck_subscription_period_order`: `CHECK (current_period_end > current_period_start)`
  - `ix_prof_subscriptions_profile_status`: `INDEX (professional_profile_id, status)`

---

#### 9. `commission_rules` (Model: `CommissionRule`)
- **Table Name:** `commission_rules`
- **Module:** `psychhub_db.models.payments` (Lines 437–482)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Rule ID |
  | `rule_name` | `varchar(128)` | NO | None | - | Identifying rule name |
  | `target_type` | `varchar(32)` | NO | `'session'` | - | Commercial target (`'session'`, `'programme'`) |
  | `percentage_rate` | `numeric(5, 2)` | NO | `10.00` | 5, 2 | Percentage cut (0.00% to 100.00%) |
  | `fixed_fee` | `numeric(12, 2)` | NO | `0.00` | 12, 2 | Fixed base fee |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `effective_from` | `timestamptz` | NO | `utcnow` | - | Effective window start |
  | `effective_to` | `timestamptz` | YES | None | - | Optional expiry window end |
  | `is_active` | `boolean` | NO | `True` | - | Active policy flag |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Creation timestamp |
- **Constraints & Indexes:**
  - `pk_commission_rules`: `PRIMARY KEY (id)`
  - `ck_commission_rules_ck_comm_rate_range`: `CHECK (percentage_rate >= 0 AND percentage_rate <= 100)`
  - `ck_commission_rules_ck_comm_fixed_fee_non_negative`: `CHECK (fixed_fee >= 0)`
  - `ck_commission_rules_ck_comm_target_type`: `CHECK (target_type IN ('session', 'programme'))`

---

#### 10. `professional_earnings` (Model: `ProfessionalEarning`)
- **Table Name:** `professional_earnings`
- **Module:** `psychhub_db.models.payments` (Lines 489–547)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Earning record ID |
  | `professional_profile_id`| `uuid` | NO | None | - | FK to `professional_profiles.id` |
  | `source_type` | `varchar(32)` | NO | None | - | Revenue source (`'session'`, `'programme'`) |
  | `source_id` | `uuid` | NO | None | - | Source session or programme ID |
  | `allocation_id` | `uuid` | NO | None | - | FK to `payment_allocations.id` (UNIQUE) |
  | `commission_rule_id`| `uuid` | YES | None | - | FK to `commission_rules.id` |
  | `gross_amount` | `numeric(12, 2)` | NO | None | 12, 2 | Gross transaction value |
  | `platform_commission`| `numeric(12, 2)` | NO | None | 12, 2 | Platform take amount |
  | `processing_fee` | `numeric(12, 2)` | NO | None | 12, 2 | Payment gateway fee |
  | `net_earning` | `numeric(12, 2)` | NO | None | 12, 2 | Net amount payable to professional |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `status` | `varchar(32)` | NO | `'accrued'` | - | Earning status |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Accrual timestamp |
- **Foreign Keys:**
  - `fk_professional_earnings_professional_profile_id_professional_profiles`: `FOREIGN KEY (professional_profile_id) REFERENCES professional_profiles(id)`
  - `fk_professional_earnings_allocation_id_payment_allocations`: `FOREIGN KEY (allocation_id) REFERENCES payment_allocations(id)`
  - `fk_professional_earnings_commission_rule_id_commission_rules`: `FOREIGN KEY (commission_rule_id) REFERENCES commission_rules(id)`
- **Constraints & Indexes:**
  - `pk_professional_earnings`: `PRIMARY KEY (id)`
  - `uq_professional_earnings_allocation_id`: `UNIQUE (allocation_id)`
  - `ck_professional_earnings_ck_earning_positive_gross`: `CHECK (gross_amount > 0)`
  - `ck_professional_earnings_ck_earning_commission_non_negative`: `CHECK (platform_commission >= 0)`
  - `ck_professional_earnings_ck_earning_fee_non_negative`: `CHECK (processing_fee >= 0)`
  - `ck_professional_earnings_ck_earning_net_calculation`: `CHECK (net_earning = gross_amount - platform_commission - processing_fee)`
  - `ck_professional_earnings_ck_earning_status`: `CHECK (status IN ('accrued', 'available', 'paid_out', 'reversed'))`
  - `ck_professional_earnings_ck_earning_source_type`: `CHECK (source_type IN ('session', 'programme'))`
  - `ix_earnings_profile_status`: `INDEX (professional_profile_id, status)`

---

### 2.2 Financial Ledger Domain (`psychhub_db.models.finance`)

#### 11. `ledger_accounts` (Model: `LedgerAccount`)
- **Table Name:** `ledger_accounts`
- **Module:** `psychhub_db.models.finance` (Lines 37–74)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Description |
  |:---|:---|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | Account ID |
  | `account_code` | `varchar(64)` | NO | None | Unique numerical code (e.g. `'1000'`, `'2000'`) |
  | `account_name` | `varchar(128)` | NO | None | Account title |
  | `account_type` | `varchar(32)` | NO | None | Category (`'asset'`, `'liability'`, `'equity'`, `'revenue'`, `'expense'`) |
  | `normal_balance` | `varchar(16)` | NO | `'debit'` | Normal accounting balance (`'debit'` or `'credit'`) |
  | `currency` | `varchar(3)` | NO | `'KES'` | Operating currency |
  | `parent_account_id`| `uuid` | YES | None | FK to parent `ledger_accounts.id` |
  | `is_active` | `boolean` | NO | `True` | Active status flag |
  | `created_at` | `timestamptz` | NO | `utcnow` | Creation timestamp |
- **Foreign Keys:**
  - `fk_ledger_accounts_parent_account_id_ledger_accounts`: `FOREIGN KEY (parent_account_id) REFERENCES ledger_accounts(id)`
- **Constraints & Indexes:**
  - `pk_ledger_accounts`: `PRIMARY KEY (id)`
  - `uq_ledger_accounts_account_code`: `UNIQUE (account_code)`
  - `ck_ledger_accounts_ck_ledger_account_type`: `CHECK (account_type IN ('asset', 'liability', 'equity', 'revenue', 'expense'))`
  - `ck_ledger_accounts_ck_ledger_normal_balance`: `CHECK (normal_balance IN ('debit', 'credit'))`

---

#### 12. `ledger_transactions` (Model: `LedgerTransaction`)
- **Table Name:** `ledger_transactions`
- **Module:** `psychhub_db.models.finance` (Lines 81–128)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Description |
  |:---|:---|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | Header transaction ID |
  | `transaction_reference` | `varchar(64)` | NO | None | Unique journal reference (`TXN-...`) |
  | `transaction_type` | `varchar(32)` | NO | None | Accounting transaction type |
  | `description` | `text` | YES | None | Journal entry narrative |
  | `source_document_type`| `varchar(64)` | NO | None | Source entity (e.g. `'payment'`, `'payout'`, `'payment_allocation'`) |
  | `source_document_id` | `uuid` | NO | None | Source entity UUID |
  | `is_posted` | `boolean` | NO | `False` | Posting state flag (unposted draft vs posted) |
  | `posted_at` | `timestamptz` | YES | None | Posting timestamp |
  | `voided_at` | `timestamptz` | YES | None | Void timestamp |
  | `voided_by_transaction_id`| `uuid` | YES | None | FK to reversing `ledger_transactions.id` |
  | `created_at` | `timestamptz` | NO | `utcnow` | Creation timestamp |
- **Foreign Keys:**
  - `fk_ledger_transactions_voided_by_transaction_id_ledger_transactions`: `FOREIGN KEY (voided_by_transaction_id) REFERENCES ledger_transactions(id)`
- **Constraints & Indexes:**
  - `pk_ledger_transactions`: `PRIMARY KEY (id)`
  - `uq_ledger_transactions_transaction_reference`: `UNIQUE (transaction_reference)`
  - `ck_ledger_transactions_ck_ledger_txn_type`: `CHECK (transaction_type IN ('payment_received', 'commission_earned', 'professional_payout', 'refund_issued', 'adjustment', 'reversal'))`
  - `ix_ledger_txn_source`: `INDEX (source_document_type, source_document_id)`
  - `ix_ledger_txn_posted`: `INDEX (is_posted)`
- **Database Trigger:**
  - `trg_ledger_transaction_balance` (BEFORE UPDATE): Calls `check_ledger_transaction_balance()`. Asserts `COUNT >= 2` entries and $\sum \text{Debits} = \sum \text{Credits}$ before allowing `is_posted` to become `True`.

---

#### 13. `ledger_entries` (Model: `LedgerEntry`)
- **Table Name:** `ledger_entries`
- **Module:** `psychhub_db.models.finance` (Lines 134–176)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Line item ID |
  | `transaction_id` | `uuid` | NO | None | - | FK to `ledger_transactions.id` (RESTRICT) |
  | `account_id` | `uuid` | NO | None | - | FK to `ledger_accounts.id` (RESTRICT) |
  | `entry_type` | `varchar(16)` | NO | None | - | Line side (`'debit'` or `'credit'`) |
  | `amount` | `numeric(12, 2)` | NO | None | 12, 2 | Line amount (verified decimal) |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `description` | `text` | YES | None | - | Line item narrative |
  | `sequence_order` | `integer` | NO | `1` | - | Visual / balancing line order |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Inception timestamp |
- **Foreign Keys:**
  - `fk_ledger_entries_transaction_id_ledger_transactions`: `FOREIGN KEY (transaction_id) REFERENCES ledger_transactions(id)`
  - `fk_ledger_entries_account_id_ledger_accounts`: `FOREIGN KEY (account_id) REFERENCES ledger_accounts(id)`
- **Constraints & Indexes:**
  - `pk_ledger_entries`: `PRIMARY KEY (id)`
  - `ck_ledger_entries_ck_entry_positive_amount`: `CHECK (amount > 0)`
  - `ck_ledger_entries_ck_entry_type`: `CHECK (entry_type IN ('debit', 'credit'))`
  - `ix_ledger_entry_transaction`: `INDEX (transaction_id)`
  - `ix_ledger_entry_account`: `INDEX (account_id)`
- **Database Trigger:**
  - `trg_ledger_entry_immutable` (BEFORE DELETE OR UPDATE): Calls `enforce_posted_ledger_immutability()`. Raises exception if parent transaction has `is_posted = True`.

---

#### 14. `payouts` (Model: `Payout`)
- **Table Name:** `payouts`
- **Module:** `psychhub_db.models.finance` (Lines 183–239)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Payout batch ID |
  | `payout_reference` | `varchar(64)` | NO | None | - | Unique system reference (`PO-...`) |
  | `professional_profile_id`| `uuid` | NO | None | - | FK to `professional_profiles.id` |
  | `total_amount` | `numeric(12, 2)` | NO | None | 12, 2 | Total disbursement value |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `payout_provider` | `varchar(32)` | NO | `'mpesa_b2c'` | - | Disbursing gateway (`'mpesa_b2c'`) |
  | `provider_payout_reference`| `varchar(128)`| YES | None | - | Gateway transaction ID |
  | `status` | `varchar(32)` | NO | `'scheduled'` | - | Payout lifecycle state |
  | `failure_reason` | `text` | YES | None | - | Rejection or gateway error details |
  | `initiated_at` | `timestamptz` | NO | `utcnow` | - | Batch creation timestamp |
  | `completed_at` | `timestamptz` | YES | None | - | Settlement timestamp |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Creation timestamp |
- **Foreign Keys:**
  - `fk_payouts_professional_profile_id_professional_profiles`: `FOREIGN KEY (professional_profile_id) REFERENCES professional_profiles(id)`
- **Constraints & Indexes:**
  - `pk_payouts`: `PRIMARY KEY (id)`
  - `uq_payouts_payout_reference`: `UNIQUE (payout_reference)`
  - `ck_payouts_ck_payout_minimum_amount`: `CHECK (total_amount >= 1000.00)`
  - `ck_payouts_ck_payout_status`: `CHECK (status IN ('scheduled', 'processing', 'completed', 'failed', 'cancelled'))`
  - `ix_payouts_profile_status`: `INDEX (professional_profile_id, status)`

---

#### 15. `payout_items` (Model: `PayoutItem`)
- **Table Name:** `payout_items`
- **Module:** `psychhub_db.models.finance` (Lines 246–274)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Payout line ID |
  | `payout_id` | `uuid` | NO | None | - | FK to `payouts.id` (ON DELETE CASCADE) |
  | `earning_id` | `uuid` | NO | None | - | FK to `professional_earnings.id` (UNIQUE) |
  | `amount` | `numeric(12, 2)` | NO | None | 12, 2 | Earning amount disbursed |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
- **Foreign Keys:**
  - `fk_payout_items_payout_id_payouts`: `FOREIGN KEY (payout_id) REFERENCES payouts(id) ON DELETE CASCADE`
  - `fk_payout_items_earning_id_professional_earnings`: `FOREIGN KEY (earning_id) REFERENCES professional_earnings(id)`
- **Constraints & Indexes:**
  - `pk_payout_items`: `PRIMARY KEY (id)`
  - `uq_payout_items_earning_id`: `UNIQUE (earning_id)` (Guarantees earning is included in at most ONE payout)
  - `ck_payout_items_ck_payout_item_positive_amount`: `CHECK (amount > 0)`

---

#### 16. `reconciliation_records` (Model: `ReconciliationRecord`)
- **Table Name:** `reconciliation_records`
- **Module:** `psychhub_db.models.finance` (Lines 280–326)
- **Primary Key:** `id` (`UUID`, PK, default `uuid.uuid4`)
- **Columns:**
  | Column Name | PostgreSQL Type | Nullable | Default | Precision/Scale | Description |
  |:---|:---|:---:|:---:|:---:|:---|
  | `id` | `uuid` | NO | None | - | Reconciliation run ID |
  | `reconciliation_reference`| `varchar(64)` | NO | None | - | Unique reference (`REC-...`) |
  | `reconciliation_type` | `varchar(32)` | NO | None | - | e.g. `'gateway_settlement'`, `'ledger_audit'` |
  | `period_start` | `timestamptz` | NO | None | - | Audited window start |
  | `period_end` | `timestamptz` | NO | None | - | Audited window end |
  | `currency` | `varchar(3)` | NO | `'KES'` | - | Currency code |
  | `expected_total` | `numeric(12, 2)` | NO | None | 12, 2 | Expected book total |
  | `actual_total` | `numeric(12, 2)` | NO | None | 12, 2 | Provider statement actual total |
  | `discrepancy` | `numeric(12, 2)` | NO | None | 12, 2 | Variance (`actual - expected`) |
  | `status` | `varchar(32)` | NO | `'pending_review'` | - | Audit resolution state |
  | `notes` | `text` | YES | None | - | Variance commentary |
  | `performed_by_user_id`| `uuid` | NO | None | - | FK to `users.id` (Finance Manager) |
  | `created_at` | `timestamptz` | NO | `utcnow` | - | Reconciliation execution timestamp |
- **Foreign Keys:**
  - `fk_reconciliation_records_performed_by_user_id_users`: `FOREIGN KEY (performed_by_user_id) REFERENCES users(id)`
- **Constraints & Indexes:**
  - `pk_reconciliation_records`: `PRIMARY KEY (id)`
  - `uq_reconciliation_records_reconciliation_reference`: `UNIQUE (reconciliation_reference)`
  - `ck_reconciliation_records_ck_recon_period_order`: `CHECK (period_end > period_start)`
  - `ck_reconciliation_records_ck_recon_status`: `CHECK (status IN ('pending_review', 'balanced', 'discrepancy_found', 'resolved'))`

---

## 3. Alembic Migrations & Database-Level Mechanisms

### 3.1 Migration History & Deployment Status
- **Location:** `database/alembic/versions/`
- **Current Revision:** `031e6e8c762e` (`031e6e8c762e_initial_schema.py`)
- **Status:** Head reached (`alembic heads` reports `031e6e8c762e (head)`).
- **Physical Verification:** Querying `alembic_version` in `psychhub_db` confirms `version_num = '031e6e8c762e'`.
- **Pending Migrations:** Zero. All 16 financial tables are fully defined and created in the initial schema baseline.

### 3.2 Database Triggers Analysis

Alembic initial schema defines two specific PL/pgSQL functions and triggers for the financial ledger:

#### 1. `check_ledger_transaction_balance()` and `trg_ledger_transaction_balance`
- **Attached To:** `ledger_transactions`
- **Timing:** `BEFORE UPDATE`
- **Logic:**
  ```sql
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
  ```
- **Architectural Consequence:** Because this trigger fires on `BEFORE UPDATE`, the application service must always create a ledger transaction as unposted (`is_posted = False`), insert all associated `ledger_entries`, and then update `is_posted = True` in a single transaction. Direct inserts with `is_posted = True` would bypass the update trigger unless checked by application invariants.

#### 2. `enforce_posted_ledger_immutability()` and `trg_ledger_entry_immutable`
- **Attached To:** `ledger_entries`
- **Timing:** `BEFORE DELETE OR UPDATE`
- **Logic:**
  ```sql
  IF TG_TABLE_NAME = 'ledger_transactions' THEN
      IF OLD.is_posted = TRUE THEN
          IF NEW.is_posted <> OLD.is_posted OR NEW.transaction_reference <> OLD.transaction_reference OR NEW.transaction_type <> OLD.transaction_type THEN
              RAISE EXCEPTION 'Cannot modify core fields of a posted ledger transaction %', OLD.id;
          END IF;
      END IF;
  ELSIF TG_TABLE_NAME = 'ledger_entries' THEN
      SELECT is_posted INTO v_posted FROM ledger_transactions WHERE id = OLD.transaction_id;
      IF v_posted = TRUE THEN
          RAISE EXCEPTION 'Cannot update or delete ledger entry % belonging to posted transaction %', OLD.id, OLD.transaction_id;
      END IF;
  END IF;
  ```
- **Discrepancy / Gap:** Notice that while the PL/pgSQL function handles `TG_TABLE_NAME = 'ledger_transactions'`, Alembic migration `031e6e8c762e` ONLY created `trg_ledger_entry_immutable` on `ledger_entries`. No trigger was attached to `ledger_transactions` for immutability! (Documented in Section 6).

---

## 4. Seed Data & Reference Catalogs (`psychhub_db.seeds.run_seeds.py`)

The seeding script `database/src/psychhub_db/seeds/run_seeds.py` populates baseline reference data idempotently:

### 4.1 Payment Providers (`payment_providers`)
1. `mpesa_c2b`: Safaricom M-Pesa Express (STK Push), `mobile_money`, config: `config/mpesa_c2b`
2. `mpesa_b2c`: Safaricom M-Pesa B2C Payouts, `mobile_money`, config: `config/mpesa_b2c`
3. `card_gateway`: Stripe / DPO Card Gateway, `card_gateway`, config: `config/card_gateway`

### 4.2 Subscription Plans (`subscription_plans`)
1. `basic_pro`: Professional Basic, `monthly`, KES 2,500.00
2. `standard_pro`: Professional Standard, `monthly`, KES 5,000.00
3. `premium_pro`: Professional Premium, `monthly`, KES 9,000.00
*(Note: Annual subscription plans are omitted from seeds; see Section 6).*

### 4.3 Commission Rules (`commission_rules`)
1. `standard_session_commission`: target `session`, 10.00%, fixed fee KES 0.00
2. `standard_programme_commission`: target `programme`, 15.00%, fixed fee KES 0.00
3. `premium_session_commission`: target `session`, 7.00%, fixed fee KES 0.00

### 4.4 Canonical Chart of Accounts (`ledger_accounts`)
| Account Code | Account Name | Type | Normal Balance | Currency |
|:---:|:---|:---:|:---:|:---:|
| `1000` | Cash & Payment Clearing (M-Pesa/Bank) | Asset | Debit | KES |
| `1100` | Accounts Receivable - Clients | Asset | Debit | KES |
| `2000` | Accounts Payable - Professionals | Liability | Credit | KES |
| `2100` | Customer Unearned Revenue / Escrow | Liability | Credit | KES |
| `4000` | Platform Commission Revenue | Revenue | Credit | KES |
| `4100` | Subscription Revenue | Revenue | Credit | KES |
| `5000` | Payment Gateway Processing Fees | Expense | Debit | KES |
| `5100` | Refunds & Adjustments Expense | Expense | Debit | KES |

---

## 5. Existing Test Suites & Database Fixtures

### 5.1 Test Harness Architecture (`database/tests/conftest.py`)
- **Connection Fixture:** `test_engine` creates a pooled connection to `postgresql+psycopg://postgres:2030@localhost:5432/psychhub_test`. If PostgreSQL is unreachable, it logs a warning and falls back to an in-memory SQLite engine (`sqlite:///:memory:`).
- **Session Isolation:** `db_session` provides a function-scoped session bound to a transaction that joins with savepoint mode (`join_transaction_mode="create_savepoint"`). After each test, the transaction is unconditionally rolled back, guaranteeing complete isolation without state leakage.
- **RLS Context:** `transaction_context` executes PostgreSQL `SET LOCAL` statements to test Row-Level Security contexts.

### 5.2 Financial Test Suites
1. **`database/tests/finance/test_ledger_balancing.py`**:
   - `test_balanced_transaction_posts_successfully`: Validates that a balanced 2-entry transaction (Debit 2500, Credit 2500) posts.
   - `test_unbalanced_transaction_rejected`: Confirms an unbalanced transaction (Debit 2500 vs Credit 2000) fails validation.
   - `test_multi_currency_balancing_per_currency`: Asserts that multi-currency transactions must balance independently per currency (Debit 100 USD cannot balance Credit 13000 KES).
   - `test_posted_transaction_immutability`: Verifies updating posted entries triggers rejection.
2. **`database/tests/finance/test_payment_idempotency.py`**:
   - `test_duplicate_webhook_processed_idempotently`: Tests that duplicate callbacks with identical `idempotency_key` are detected and flagged as `'duplicate'` without creating duplicate allocations or payments.
   - `test_refund_allocation_ceiling_enforcement`: Tests that cumulative refunds are blocked from exceeding the original allocation amount (KES 3,000 + KES 2,000 = KES 5,000 allowed; KES 500 excess rejected).
3. **`database/tests/e2e/test_workflow_09_10_11_finance_ledger_payout.py`**:
   - `test_complete_finance_commission_earning_and_payout_flow`: E2E verification of practitioner subscription, KES 5,000 session payment, 10% commission calculation (KES 500) + gateway fee (KES 75) = KES 4,425 net earning, 4-line double-entry balanced posting, and payout completion.
   - `test_payout_minimum_threshold_rejection`: Validates that payouts under KES 1,000 violate constraint `ck_payout_minimum_amount`.

---

## 6. Schema Gaps & Discrepancies vs Group E Specifications

| Gap ID | Dimension | Group E Specification | Existing Database State | Impact & Group E Implementation Requirement |
|:---:|:---|:---|:---|:---|
| **GAP-01** | `in_payout` Status in `professional_earnings` | `professional_earnings_and_payout_lifecycle.md` specifies state machine: `accrued -> available -> in_payout -> paid_out`. | Check constraint `ck_earning_status` allows ONLY `('accrued', 'available', 'paid_out', 'reversed')`. | **Critical**: Backend must NOT write `status = 'in_payout'` to `professional_earnings`. An earning is locked in a payout batch via `payout_items.earning_id` (`uq_payout_items_earning_id`), remaining `available` until payout completion changes it to `paid_out`. |
| **GAP-02** | Test Stub Status Enum Divergence | `ck_payments_ck_payment_status` requires `'completed'`. `ck_financial_obligations_ck_obligation_status` requires `'paid'`. | `tests/schema_helper.py` omitted check constraints. Existing tests used `'successful'` for payments and `'fulfilled'` for obligations. | **High**: Tests using real models `psychhub_db.models` must use `'completed'` and `'paid'`. Using `'successful'` or `'fulfilled'` will fail check constraints on PostgreSQL. |
| **GAP-03** | Missing Immutability Trigger on `ledger_transactions` | Specifications require posted transactions cannot have core fields mutated. | `enforce_posted_ledger_immutability()` handles `ledger_transactions`, but migration `031e6e8c762e` only created `trg_ledger_entry_immutable` on `ledger_entries`. | **Medium**: Wave 1 prohibits DDL changes. Application layer services must enforce immutability on `ledger_transactions` before relying on DB triggers. |
| **GAP-04** | Invoices Table Omission | Fulfills commercial invoicing. | Zero `invoices` table exists in database. | **By Design**: Section 3 of `database_entity_mapping_to_phase5.md` specifies Dynamic Invoice Synthesis: dynamic SQL view combining `financial_obligations`, `payment_allocations`, and `payments`. |
| **GAP-05** | Wallets & Financial Policy Tables | General terminology used in financial requirements. | No `wallets` or `financial_policies` tables exist. | **By Design**: Handled via `commission_rules`, `subscription_plans`, and professional earnings/payouts. |
| **GAP-06** | Annual Subscription Plans Omission | Proposal and `ck_plan_billing_interval` support `'annual'` plans. | `run_seeds.py` seeded zero annual plans (only monthly `basic_pro`, `standard_pro`, `premium_pro`). | **Low**: Awaiting formal PO approval per Decision Package `DEC-COMM-02` before inserting annual plan rows. |
| **GAP-07** | Gateway Fee Deduction Paradox | Platform absorbs payment gateway fees. | Check constraint `ck_earning_net_calculation` mandates `net = gross - commission - processing_fee`. | **Operational Alignment**: To absorb fees, application must set `processing_fee = 0.00` on `professional_earnings` so professional receives `gross - commission`, and book gateway charges directly to Account `5000`. |

---

## 7. Survey Conclusion & Actionable Guidance for Group E Implementation

1. **No Migrations Required**: The existing schema in `psychhub_db` and Alembic baseline `031e6e8c762e` is 100% compliant with the Wave 1 mandate of zero schema modification.
2. **Model Import Source**: Services must import models directly from `psychhub_db.models.payments` and `psychhub_db.models.finance` (never from `tests.schema_helper`).
3. **Enum Adherence**: All service code and event handlers must use canonical check-constraint enum values:
   - `Payment.status`: `'initiated'`, `'pending'`, `'completed'`, `'failed'`, `'cancelled'`, `'refunded'`
   - `FinancialObligation.status`: `'pending'`, `'partially_paid'`, `'paid'`, `'cancelled'`, `'waived'`
   - `ProfessionalEarning.status`: `'accrued'`, `'available'`, `'paid_out'`, `'reversed'`
4. **Posting Discipline**: Always insert `LedgerTransaction` with `is_posted = False`, insert all `LedgerEntry` items, and then update `is_posted = True` to trigger `trg_ledger_transaction_balance`.
